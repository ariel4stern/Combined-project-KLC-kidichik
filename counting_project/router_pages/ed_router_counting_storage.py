from datetime import datetime, date

import pandas as pd
from fastapi import APIRouter, HTTPException
from typing import Optional, Dict, List, Any

from pydantic import Field, BaseModel,model_validator

from dal_pages.ed_dal_counting_storage import (
    get_table_counting_storage,
    get_row_counting_storage_date,
    insert_counting_storage_row,
    delete_counting_storage_row,
    create_table_counting_storage,
    get_counting_storage_by_number_dal,
    get_counting_storage_by_range,
    restore_counting_storage_backup as restore_storage_backup_dal,
)
from dal_pages.ec_dal_counting_table import (
    get_all_rows_counting_table
)
counting_storage_router = APIRouter(
    prefix='/counting_storage',
    tags=['Counting Storage'],
)
class DateCounting(BaseModel):
    year: Optional[int] = Field(None,gt=2025)
    month: Optional[int] = Field(None,ge=1,le=12)
    day: Optional[int] = Field(None,ge=1,le=31)

class DateCountingNum(BaseModel):
    year: int = Field(..., gt=2025)
    month: Optional[int] = Field(None, ge=1, le=12)
    day: Optional[int] = Field(None, ge=1, le=31)
    store_number: Optional[int] = Field(None, gt=0)

    @model_validator(mode='after')
    def validate_date(self):
        if self.day is not None and self.month is None:
            raise ValueError("Month is required when day is provided")
        return self

class DateToDateCounting(BaseModel):
    year: int = Field(..., gt=2025)
    month: int = Field(..., ge=1, le=12)
    day: int = Field(..., ge=1, le=31)

    @property
    def date_value(self) -> date:
        return date(self.year, self.month, self.day)


class RangeCounting(BaseModel):
    start_date: DateToDateCounting
    end_date: DateToDateCounting

    store_number: Optional[int] = Field(None, gt=0)
    monthly: bool = True

    @model_validator(mode='after')
    def validate_range(self):

        if self.start_date.date_value > self.end_date.date_value:
            raise ValueError(
                'Start date must be before end date'
            )

        return self


class StoreCounting(BaseModel):
    store_number: int = Field(gt=0)
    cartoons_count: Optional[int] = Field(None, ge=0)
    bags_count: Optional[int] = Field(None, ge=0)
    note : Optional[str] = Field(None)

class CountingStorage(BaseModel):

    stores: List[StoreCounting] = Field(
        min_length=1,
        max_length=500
    )

    @model_validator(mode='after')
    def check_duplicate_stores(self):

        store_numbers = [
            store.store_number
            for store in self.stores
        ]

        if len(store_numbers) != len(set(store_numbers)):
            raise ValueError("Duplicate store numbers")

        return self

class DeleteDateCounting(BaseModel):
    year: int = Field(...,gt=2025)
    month: int = Field(...,ge=1,le=12)
    day: int = Field(...,ge=1,le=31)


def restore_counting_storage_backup():
    try:
        restored = restore_storage_backup_dal()
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail='קובץ הגיבוי של הספירות לא נמצא.') from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except OSError as error:
        raise HTTPException(status_code=500, detail='קריאת קובץ הגיבוי נכשלה. יש לבדוק הרשאות וקובץ פגום.') from error
    return {'status': 'Success', 'restored_rows': restored}

@counting_storage_router.get('/')
def get_counting_storage_table():
    counting_storage_t = get_table_counting_storage()
    if counting_storage_t is None:
        raise HTTPException(status_code=404, detail="Counting Storage Table not found")

    return {
        'status':'Success',
        'data': counting_storage_t
    }

@counting_storage_router.get('/date')
def get_counting_storage_by_date(date:DateCounting):
    counting_storage_r = get_row_counting_storage_date(year=date.year,month=date.month,day=date.day)
    if counting_storage_r is None:
        raise HTTPException(status_code=404, detail="Counting Storage Row not found")
    return {
        'status': 'Success',
        'data': counting_storage_r}


def get_counting_storage_store_numbers(date: DateCounting) -> List[int]:
    counting_storage = get_counting_storage_by_date(date)
    rows = counting_storage.get('data') or []
    store_numbers = set()
    for row in rows:
        for store in (row.get('counting_table') or {}).get('stores', []):
            store_number = store.get('store_number')
            if store_number is not None and int(store_number) > 0:
                store_numbers.add(int(store_number))
    return sorted(store_numbers)


def get_counting_storage_range_store_numbers(dates: RangeCounting) -> List[int]:
    rows = get_counting_storage_by_range(
        dates.start_date.date_value.isoformat(), dates.end_date.date_value.isoformat()
    )
    store_numbers = set()
    for row in rows:
        for store in (row.get('counting_table') or {}).get('stores', []):
            store_number = store.get('store_number')
            if store_number is not None and int(store_number) > 0:
                store_numbers.add(int(store_number))
    return sorted(store_numbers)


@counting_storage_router.get('/number')
def get_counting_storage_by_number(number:int,date:DateCounting):
    counting_storage_list = get_counting_storage_by_number_dal(number,month=date.month,day=date.day,year=date.year)
    if counting_storage_list is None:
        raise HTTPException(status_code=404, detail="Counting Storage Row not found")
    return {
        'status': 'Success',
        'data': counting_storage_list
    }
def cartoons_bags_calc(counting_storage_l:List,fun_date:DateCountingNum,mode:str="date",monthly:bool=False):
    day = fun_date.day
    month = fun_date.month

    if mode == "range":

        day = None
        if monthly:
            month = None




    tables = [counting_storage_l[i]['counting_table']['stores'] for i in range(len(counting_storage_l))]


    if fun_date.store_number is not None:
        tables = [
            [d for d in table if d['store_number'] == fun_date.store_number]
            for table in tables
        ]

    c_l = [];    b_l = [];    d_l = []
    if day is not None:
        print(1)
        c = sum((d.get('cartoons_count') or 0) for d in tables[0])
        b = sum((d.get('bags_count') or 0) for d in tables[0])

        df = pd.DataFrame({
            "date": [f"{counting_storage_l[0]['day']}.{counting_storage_l[0]['month']}.{counting_storage_l[0]["year"]}"],
            "cartoons_count": [c],
            "bags_count": [b],
            "total_cartoons_bags": [c + b]

        }, columns=['date', 'cartoons_count', 'bags_count', 'total_cartoons_bags'])

        return df


    elif day is None and month is not None:

        print(2)
        for i in range(len(tables)):
            c = sum((d.get('cartoons_count') or 0) for d in tables[i])
            b = sum((d.get('bags_count') or 0) for d in tables[i])
            d = f"{counting_storage_l[i]["year"]}.{counting_storage_l[i]["month"]}.{counting_storage_l[i]['day']}"
            c_l.append(c);            b_l.append(b);            d_l.append(d)
        c_l.append(sum(c_l));        b_l.append(sum(b_l));        d_l.append(f"סך הכל {counting_storage_l[0]["year"]}.{counting_storage_l[0]["month"]}")
        df = pd.DataFrame({
            "date": d_l,
            "cartoons_count": c_l,
            "bags_count": b_l
        }, columns=['date', 'cartoons_count', 'bags_count'])

        df["total_cartoons_bags"] = df['cartoons_count'] + df['bags_count']
        return  df


    elif day is None and month is None:
        print(3)
        for i in range(len(tables)):
            c = sum((d.get('cartoons_count') or 0) for d in tables[i])
            b = sum((d.get('bags_count') or 0) for d in tables[i])
            d = f"{counting_storage_l[i]["year"]}.{counting_storage_l[i]["month"]}"
            c_l.append(c);            b_l.append(b);            d_l.append(d)
        c_l.append(sum(c_l));        b_l.append(sum(b_l));        d_l.append(f'סך הכל {counting_storage_l[0]["year"]}')
        df = pd.DataFrame({
            "date": d_l,
            "cartoons_count": c_l,
            "bags_count": b_l
        }, columns=['date', 'cartoons_count', 'bags_count'])
        df["total_cartoons_bags"] = df['cartoons_count'] + df['bags_count']
        df = df.groupby('date', as_index=False).sum(numeric_only=True)
        return df

    else:
        raise HTTPException(status_code=404, detail="Failure, after all conditions ")

@counting_storage_router.get('/date/number')
def get_counting_storage_date_number(fun_date:DateCountingNum):
    counting_storage_list = get_row_counting_storage_date(
        year=fun_date.year, month=fun_date.month, day=fun_date.day
    )
    if counting_storage_list is None:
        raise HTTPException(status_code=404, detail="Counting Storage Row not found")
    df = cartoons_bags_calc(counting_storage_l=list(counting_storage_list),
                            fun_date=fun_date)
    return {"status":"success","data":df}

@counting_storage_router.get('/range/number')
def get_counting_storage_range(dates:RangeCounting):
    start = dates.start_date.date_value.isoformat()
    end = dates.end_date.date_value.isoformat()
    tables_list = get_counting_storage_by_range(start,end)
    if not tables_list:
        raise HTTPException(status_code=404, detail="Counting Storage Row not found")
    df = cartoons_bags_calc(tables_list,fun_date=DateCountingNum(year=dates.start_date.year,
                                                                 month=dates.start_date.month,
                                                                 day=None,
                                                                 store_number=dates.store_number),
                            mode="range",
                            monthly=dates.monthly)
    return {"status":"success","data":df}

@counting_storage_router.post('/in')
def insert_new_counting_row(counting_data:CountingStorage):
    week_day = str(datetime.now().strftime('%A'))
    year = int(datetime.now().strftime('%Y'))
    month = int(datetime.now().strftime('%m'))
    day = int(datetime.now().strftime('%d'))
    json_data = counting_data.model_dump_json()
    try:
        inserted = insert_counting_storage_row(counting_data=json_data,year=year,month=month,day=day,week_day=week_day)
    except OSError as error:
        raise HTTPException(status_code=500,
                            detail='הספירה נשמרה באחסון, אך קובץ הגיבוי לא עודכן. יש לבדוק מקום פנוי והרשאות כתיבה.') from error
    if not inserted:
        raise HTTPException(status_code=404, detail="Counting Storage Row Failed to be inserted")
    return {
        'status':'Success',
        'data': get_row_counting_storage_date(year=year,month=month,day=day)
    }

@counting_storage_router.post('/in/auto')
def insert_row_from_dal_counting_table():
    data = pd.DataFrame(get_all_rows_counting_table())
    print(f"counting table: {data}")
    if data.empty:
        raise HTTPException(status_code=404, detail="Today Counting table Not Found")
    data = data.astype(object).where(data.notna(), None)
    data = {"stores": data.to_dict(orient='records')}
    to_insert = CountingStorage(**data)
    return insert_new_counting_row(to_insert)

@counting_storage_router.delete('/delete')
def delete_counting_storage_by_date(date:DeleteDateCounting):
    deleted = delete_counting_storage_row(year=date.year,month=date.month,day=date.day)
    if not deleted:
        raise HTTPException(status_code=404, detail="Counting Storage Row Failed to be deleted")
    return {
        'status':'Success',
        'table': get_table_counting_storage()
    }
