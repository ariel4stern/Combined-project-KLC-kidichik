import json
import os
import sqlite3
import tempfile
import threading
from contextlib import contextmanager
from typing import List, Dict, Iterator, Any
from datetime import datetime
from pathlib import Path
from pydantic import model_validator
DB_NAME = "deliveries_distribution.db"
_backup_lock = threading.RLock()


def _backup_path() -> Path:
    return Path(DB_NAME).resolve().parent / 'backup' / 'counting_storage_backup.json'

@contextmanager
def get_connection() -> Iterator[sqlite3.Connection] :
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except sqlite3.OperationalError:
        conn.rollback()
        raise
    finally:
        conn.close()
def rows_exists(table_name:str) -> bool :
    query = f'''SELECT EXISTS(SELECT 1 FROM {table_name});'''
    with get_connection() as conn:
        cursor = conn.execute(query).fetchone()
        return bool(cursor[0])

def create_table_counting_storage():
    query = '''CREATE TABLE IF NOT EXISTS counting_storage (
                year INTEGER NOT NULL,
                month INTEGER NOT NULL,
                day INTEGER NOT NULL,
                week_day TEXT NOT NULL,
                counting_table TEXT NOT NULL
                );'''
    with get_connection() as conn:
        conn.execute(query)
def get_table_counting_storage() -> List[Dict[str, Any]] | None:
    query = f'''SELECT * FROM counting_storage ORDER BY year, month, day, rowid;'''
    try:
        with get_connection() as conn:
            rows = conn.execute(query).fetchall()
            if not rows:
                return []
            result = []
            for row in rows:
                row = dict(row)
                row['counting_table'] = json.loads(row['counting_table'])
                result.append(row)
            return result

    except sqlite3.OperationalError as e:
        print(str(e))
        return None

def get_row_counting_storage_date(month,day,year) -> List[Dict[str, Any]] | None | int:
    if year is None:
        year = datetime.now().year
    if all(not x for x in [year,month,day]):
        return 0
    query = f'''SELECT * FROM counting_storage WHERE'''
    params = []
    if year is not None:
        query += ''' year = ?'''
        params.append(year)
    if month is not None:
        query += ''' AND month = ?'''
        params.append(month)
    if day is not None:
        query += ''' AND day = ?'''
        params.append(day)
    query += ''' ORDER BY year, month, day, rowid'''

    with get_connection() as conn:
        rows = conn.execute(query,params).fetchall()
        if not rows:
            return None
        result = []
        for row in rows:
            row = dict(row)
            row['counting_table'] = json.loads(row['counting_table'])
            result.append(row)
        return result
def get_counting_storage_by_number_dal(number,month,day,year):
    if year is None:
        year = datetime.now().year
    if all(not x for x in [year, month, day]):
        return 0

    query = f'''SELECT * FROM counting_storage WHERE'''
    params = []
    if year is not None:
        query += ''' year = ?'''
        params.append(year)
    if month is not None:
        query += ''' AND month = ?'''
        params.append(month)
    if day is not None:
        query += ''' AND day = ?'''
        params.append(day)
    query += ''' ORDER BY year, month, day, rowid'''

    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
        if not rows:
            return None
        result = []
        for row in rows:
            row = dict(row)
            row['counting_table'] = json.loads(row['counting_table'])
            result.append(row)

    ret = []
    for row in result:
        row['counting_table']['stores'] = [i for i in row['counting_table']['stores'] if i['store_number'] == number]
        ret.append(row)

    return ret
def get_counting_storage_by_range(start_date,end_date):
    query = '''
    SELECT *
    FROM counting_storage
    WHERE date(
        year || '-' ||
        printf('%02d', month) || '-' ||
        printf('%02d', day)
    )
    BETWEEN date(?) AND date(?)
    ORDER BY year, month, day, rowid;
    '''

    with get_connection() as conn:
        rows = conn.execute(
            query,
            (start_date, end_date)
        ).fetchall()
        result = []
        for row in rows:
            entry = dict(row)
            entry['counting_table'] = json.loads(entry['counting_table'])
            result.append(entry)
        return result

def insert_counting_storage_row(year,month,day,week_day,counting_data) -> bool:
    query = f'''INSERT INTO counting_storage (year,month,day,week_day,counting_table) VALUES (?,?,?,?,?)'''

    with _backup_lock:
        with get_connection() as conn:
            cursor = conn.execute(query, (year, month, day, week_day, counting_data))
            inserted = cursor.rowcount > 0
        if inserted:
            _write_current_backup()
        return inserted


def _write_backup(rows: List[Dict[str, Any]]) -> None:
    path = _backup_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent,
                                         prefix=path.name + '.', suffix='.tmp', delete=False) as temporary:
            temporary_path = Path(temporary.name)
            json.dump({'version': 1, 'rows': rows}, temporary, ensure_ascii=False, indent=2)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def _write_current_backup() -> None:
    with _backup_lock:
        with get_connection() as conn:
            rows = conn.execute('SELECT year, month, day, week_day, counting_table '
                                'FROM counting_storage ORDER BY year, month, day, rowid').fetchall()
        if not rows:
            return
        snapshot = []
        for row in rows:
            entry = dict(row)
            entry['counting_table'] = json.loads(entry['counting_table'])
            snapshot.append(entry)
        _write_backup(snapshot)


def _validate_backup(payload: Any) -> List[Dict[str, Any]]:
    if not isinstance(payload, dict) or payload.get('version') != 1 or not isinstance(payload.get('rows'), list):
        raise ValueError('קובץ הגיבוי אינו בפורמט נתמך.')
    rows = []
    for index, entry in enumerate(payload['rows'], start=1):
        if not isinstance(entry, dict):
            raise ValueError(f'שורה {index} בקובץ הגיבוי אינה תקינה.')
        year, month, day = entry.get('year'), entry.get('month'), entry.get('day')
        week_day, table = entry.get('week_day'), entry.get('counting_table')
        if any(isinstance(value, bool) or not isinstance(value, int) for value in (year, month, day)):
            raise ValueError(f'התאריך בשורה {index} בקובץ הגיבוי אינו תקין.')
        try:
            datetime(year, month, day)
        except ValueError as error:
            raise ValueError(f'התאריך בשורה {index} בקובץ הגיבוי אינו תקין.') from error
        if not isinstance(week_day, str) or not week_day or not isinstance(table, dict) \
                or not isinstance(table.get('stores'), list):
            raise ValueError(f'נתוני הספירה בשורה {index} בקובץ הגיבוי אינם תקינים.')
        for store in table['stores']:
            if not isinstance(store, dict) or isinstance(store.get('store_number'), bool) \
                    or not isinstance(store.get('store_number'), int) or store['store_number'] <= 0:
                raise ValueError(f'נתוני החנות בשורה {index} בקובץ הגיבוי אינם תקינים.')
            if any(value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0)
                   for value in (store.get('cartoons_count'), store.get('bags_count'))):
                raise ValueError(f'נתוני החנות בשורה {index} בקובץ הגיבוי אינם תקינים.')
            if store.get('note') is not None and not isinstance(store.get('note'), str):
                raise ValueError(f'ההערה בשורה {index} בקובץ הגיבוי אינה תקינה.')
        rows.append({'year': year, 'month': month, 'day': day, 'week_day': week_day,
                     'counting_table': table})
    if not rows:
        raise ValueError('קובץ הגיבוי אינו מכיל שורות לשחזור.')
    return rows


def _row_key(entry: Dict[str, Any]) -> tuple:
    table = entry['counting_table']
    if isinstance(table, str):
        table = json.loads(table)
    return (entry['year'], entry['month'], entry['day'], entry['week_day'],
            json.dumps(table, ensure_ascii=False, sort_keys=True, separators=(',', ':')))


def restore_counting_storage_backup() -> int:
    path = _backup_path()
    with path.open('r', encoding='utf-8') as backup_file:
        payload = json.load(backup_file)
    backup_rows = _validate_backup(payload)
    create_table_counting_storage()

    query = 'INSERT INTO counting_storage (year, month, day, week_day, counting_table) VALUES (?, ?, ?, ?, ?)'
    with _backup_lock:
        with get_connection() as conn:
            existing_rows = [dict(row) for row in conn.execute(
                'SELECT year, month, day, week_day, counting_table FROM counting_storage').fetchall()]
            existing_counts = {}
            for row in existing_rows:
                key = _row_key(row)
                existing_counts[key] = existing_counts.get(key, 0) + 1
            inserted = 0
            for row in backup_rows:
                key = _row_key(row)
                if existing_counts.get(key, 0):
                    existing_counts[key] -= 1
                    continue
                conn.execute(query, (row['year'], row['month'], row['day'], row['week_day'],
                                     json.dumps(row['counting_table'], ensure_ascii=False)))
                inserted += 1
        return inserted


def update_counting_storage_row(year:int,month:int,day:int,counting_data:Dict[str,Any]) -> int:
    if not all(x for x in [year,month,day,counting_data]):
        return 0
    counting_data = json.dumps(counting_data)
    query='''UPDATE counting_storage SET counting_table = ? WHERE year = ? AND month = ? AND day = ?;'''
    with get_connection() as conn:
        cursor = conn.execute(query, (counting_data, year, month, day))
        if cursor.rowcount == 0:
            print("not such rows")
            return 0
        updated = cursor.rowcount
    _write_current_backup()
    return updated

def delete_counting_storage_row(year:int,month:int,day:int) -> bool:
    query = '''
    DELETE FROM counting_storage WHERE year = ? AND month = ? AND day = ?;'''
    with get_connection() as conn:
        cursor = conn.execute(query, (year, month, day))
        deleted = cursor.rowcount > 0
    return deleted

def refresh_counting_storage() -> bool:
    query = '''DELETE FROM counting_storage;'''
    with get_connection() as conn:
        conn.execute(query)
        if conn.execute('SELECT * FROM counting_storage;').fetchall():
            return False

        create_table_counting_storage()
        return True

