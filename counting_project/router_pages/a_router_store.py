from typing import Optional
import sqlite3

import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from dal_pages.a_dal_stores import (
    initialize_stores,
    get_store,
    get_store_table,
    insert_new_store,
    patch_store_table,
    delete_store,
    delete_stores_table
)


stores_router = APIRouter(
    prefix='/stores',
    tags=['stores']
)

class Store(BaseModel):
    store_number: int = Field(...,ge=0)
    store_name: str = Field(...,min_length=1,max_length=50)
    store_area: str = Field(...,min_length=1,max_length=20)

class StoreUpdate(BaseModel):
    store_name: Optional[str] = Field(None,min_length=1,max_length=50)
    store_area: Optional[str] = Field(None,min_length=1,max_length=20)

@stores_router.get('/')
def get_stores():
    stores = get_store_table()
    if stores is None:
        raise HTTPException(status_code=404, detail='לא נמצאו חנויות.')
    return {'status': 'הפעולה הצליחה',
            'stores': stores}
@stores_router.get('/{store_number}')
def get_exists_store(store_number: int):
    store = get_store(store_number)
    if store is None:
        raise HTTPException(status_code=404, detail=f'חנות {store_number} לא נמצאה.')
    return {'status': 'הפעולה הצליחה', 'store': store}

@stores_router.get('/areas')
def get_existing_stores_area():
    stores = get_store_table()
    if stores is None:
        raise HTTPException(status_code=404, detail='לא נמצאו חנויות.')
    stores_areas = set([store['store_area'].replace('_',' ') for store in stores])
    return {'status': 'הפעולה הצליחה', 'data': stores_areas}

@stores_router.get('/numbers')
def get_existing_stores_names_numbers():
    stores = get_store_table()
    if stores is None:
        raise HTTPException(status_code=404, detail='לא נמצאו חנויות.')
    store_options = [{'stores_numbers': store['store_number'],
                      'stores_names': store['store_name'].replace('_', ' ')} for store in stores]
    return {'status': 'הפעולה הצליחה', 'data': pd.DataFrame(store_options,
                                                            columns=['stores_numbers', 'stores_names'])}

@stores_router.post('/in')
def insert_store(store: Store):
    try:
        inserted = insert_new_store(store_number_f=store.store_number,
                                    store_name_f=store.store_name,
                                    store_area_f=store.store_area)
    except sqlite3.IntegrityError as error:
        constraint = str(error)
        if 'stores.store_number' in constraint:
            detail = f'מספר חנות {store.store_number} כבר קיים. יש לבחור מספר אחר.'
        elif 'stores.store_name' in constraint:
            detail = f"שם החנות '{store.store_name}' כבר קיים. יש לבחור שם אחר."
        else:
            detail = 'ההוספה נכשלה בגלל ערך ייחודי שכבר קיים. יש לבדוק את מספר החנות ואת שמה.'
        raise HTTPException(status_code=409, detail=detail) from error
    if inserted is None:
        raise HTTPException(status_code=409, detail='החנות לא נוספה. יש לבדוק אם המספר או השם כבר קיימים.')

    return {'status': 'הפעולה הצליחה', 'store': inserted}

@stores_router.patch('/patch/{store_number}')
def patch_store(store_number:int,update_store: StoreUpdate):
    existing_store = get_store(store_number)
    if existing_store is None:
        raise HTTPException(status_code=404, detail=f"חנות {store_number} לא נמצאה.")

    updated_store = patch_store_table(store_number=store_number,
                                      store_name=update_store.store_name,
                                      store_area=update_store.store_area)
    if updated_store == 0:
        raise HTTPException(status_code=400, detail="לא הוזן שום שינוי. מלא שם חנות, אזור או את שניהם.")

    if updated_store == 1:
        raise HTTPException(status_code=404, detail=f"חנות {store_number} לא נמצאה.")

    if updated_store == 2:
        raise HTTPException(status_code=409, detail=f"לא ניתן היה לעדכן את חנות {store_number}.")

    if updated_store is None:
        raise HTTPException(status_code=404, detail=f"חנות {store_number} לא נמצאה.")
    if not isinstance(updated_store, dict):
        raise HTTPException(status_code=500, detail=f"עדכון חנות {store_number} נכשל.")

    return {'status': 'הפעולה הצליחה', 'store': updated_store}

# To Change number of store you should first delete store and after insert the updated store as new.
@stores_router.delete('/del/{store_number}')
def delete_existing_store(store_number: int):
    existing_store = get_store(store_number)
    if existing_store is None:
        raise HTTPException(status_code=404, detail=f'חנות {store_number} לא נמצאה.')
    done = delete_store(store_number=store_number)
    if not done:
        raise HTTPException(status_code=409, detail=f'לא ניתן היה למחוק את חנות {store_number}.')
    return {'status': 'הפעולה הצליחה', 'deleted_store': existing_store}
@stores_router.delete('/refresh')
def refresh_stores():
    re_done = delete_stores_table()
    if not re_done:
        raise HTTPException(status_code=404, detail='איפוס טבלת החנויות נכשל.')

    initialize_stores()
    return {'status': 'הפעולה הצליחה', 'refresh_stores': get_store_table()}




