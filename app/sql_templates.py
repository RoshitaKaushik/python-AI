# app/sql_templates.py
import re
from datetime import datetime
from typing import Dict, Any, Tuple, Optional

# A small whitelist of allowed tables and columns (helps safety)
ALLOWED_COLUMNS = {
    'employees': ['employee_id','first_name','last_name','email','phone','department_id','job_title','joining_date','birth_date','active'],
    'departments': ['department_id','name'],
    'skills': ['skill_id','name'],
    'employee_skills': ['employee_id','skill_id','proficiency'],
    'salary': ['salary_id','employee_id','effective_from','effective_to','base_salary','bonus','currency'],
    'attendance': ['attendance_id','employee_id','date','status','check_in','check_out','notes'],
    'leave_records': ['leave_id','employee_id','leave_type','date_from','date_to','status','reason']
}

# Helper: normalize text
def clean_text(s: str) -> str:
    return s.strip().lower()

# Basic parser to detect intent and parameters
def parse_prompt(prompt: str) -> Dict[str, Any]:
    p = clean_text(prompt)

    result = {
        'intent': None,   # e.g. 'select', 'aggregate'
        'table': None,
        'filters': [],    # list of (column, op, value)
        'columns': None,  # None => all columns
        'aggregate': None,# e.g. ('avg','salary')
        'limit': None,
        'order_by': None
    }

    # detect table keywords
    if re.search(r'\bemployee|employees\b', p):
        result['table'] = 'employees'
    if re.search(r'\bsalary\b', p):
        result['table'] = 'salary'
    if re.search(r'\battendance\b|\battendances\b|\bdaily attendance\b', p):
        result['table'] = 'attendance'
    if re.search(r'\bleave\b|\bleave records\b|\bleaves\b', p):
        result['table'] = 'leave_records'
    if re.search(r'\bdepartment|departments\b', p):
        # allow department queries
        if result['table'] is None:
            result['table'] = 'departments'

    # detect aggregates
    m = re.search(r'\b(avg|average|count|sum|max|min|total)\b', p)
    if m:
        agg = m.group(1)
        # map common words
        map_agg = {'average':'avg','avg':'avg','count':'count','sum':'sum','max':'max','min':'min','total':'sum'}
        result['intent'] = 'aggregate'
        result['aggregate'] = map_agg.get(agg, agg)

    # detect top N / limit
    m = re.search(r'\b(top|first|last)\s+(\d+)', p)
    if m:
        result['limit'] = int(m.group(2))
        if m.group(1) == 'last':
            result['order_by'] = 'desc'

    # detect where by name / employee id
    m = re.search(r'name\s+is\s+([a-zA-Z\s\.]+)', p)
    if m:
        name = m.group(1).strip()
        # split into first/last if possible
        parts = name.split()
        if len(parts) >= 2:
            result['filters'].append(('first_name','=',parts[0]))
            result['filters'].append(('last_name','=',parts[-1]))
        else:
            # search either first or last:
            result['filters'].append(('first_name','like',f"%{parts[0]}%"))

    m = re.search(r'\bemployee id\s*(=|is)?\s*(\d+)', p)
    if m:
        result['filters'].append(('employee_id','=', int(m.group(2))))

    # detect department name
    m = re.search(r'department\s+is\s+([a-zA-Z\s]+)', p)
    if m:
        dept = m.group(1).strip()
        result['filters'].append(('department_name','=',dept))

    # detect date range
    m = re.search(r'from\s+(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})\s+to\s+(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})', p)
    if m:
        d1 = parse_date(m.group(1))
        d2 = parse_date(m.group(2))
        # by default apply to common columns if table is attendance or salary or leave_records
        if result['table'] == 'attendance':
            result['filters'].append(('date','between',(d1,d2)))
        elif result['table'] == 'salary':
            result['filters'].append(('effective_from','between',(d1,d2)))
        elif result['table'] == 'leave_records':
            result['filters'].append(('date_from','between',(d1,d2)))

    # detect status filter (present/absent/on_leave)
    if re.search(r'\bpresent\b', p):
        result['filters'].append(('status','=', 'present'))
    if re.search(r'\babsent\b', p):
        result['filters'].append(('status','=', 'absent'))
    if re.search(r'\bon[_\s]*leave\b|\bon leave\b', p) or re.search(r'\bleave\b', p) and result['table'] == 'attendance':
        result['filters'].append(('status','=', 'on_leave'))

    # detect columns requested
    if re.search(r'\bemail\b', p) or re.search(r'\bphone\b', p):
        cols = []
        if 'email' in p:
            cols.append('email')
        if 'phone' in p:
            cols.append('phone')
        result['columns'] = cols

    # default intent
    if result['intent'] is None:
        result['intent'] = 'select'

    return result

def parse_date(s: str) -> str:
    s = s.strip()
    # try YYYY-MM-DD
    try:
        d = datetime.strptime(s, "%Y-%m-%d")
        return d.strftime("%Y-%m-%d")
    except:
        pass
    # try mm/dd/YYYY or d/m/YYYY
    for fmt in ("%m/%d/%Y","%d/%m/%Y"):
        try:
            d = datetime.strptime(s, fmt)
            return d.strftime("%Y-%m-%d")
        except:
            pass
    # fallback: return original
    return s

# Build SQL and params from parsed intents
def build_query(parsed: dict) -> Tuple[str, list]:
    table = parsed['table'] or 'employees'
    if table not in ALLOWED_COLUMNS:
        raise ValueError("Table not allowed")

    columns = parsed['columns'] or ALLOWED_COLUMNS[table]
    if isinstance(columns, list):
        # validate
        columns = [c for c in columns if c in ALLOWED_COLUMNS[table]]
        cols_sql = ", ".join(columns)
    else:
        cols_sql = "*"

    params = []
    where_clauses = []

    for f in parsed['filters']:
        col, op, val = f
        if col == 'department_name':
            # join with departments
            where_clauses.append("departments.name = %s")
            params.append(val)
        elif op == 'between':
            where_clauses.append(f"{col} BETWEEN %s AND %s")
            params.extend([val[0], val[1]])
        elif op == 'like':
            where_clauses.append(f"{col} LIKE %s")
            params.append(val)
        else:
            # safe mapping - only allow columns that exist OR pre-approved pseudo columns
            if col in ALLOWED_COLUMNS.get(table,[]):
                where_clauses.append(f"{col} {op} %s")
                params.append(val)
            else:
                # if the column isn't in table but is department_name, we'll join department
                # otherwise ignore
                pass

    where_sql = (" WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

    if parsed['intent'] == 'aggregate' and parsed['aggregate']:
        # pick a numeric column default for aggregation depending on table
        agg_col = None
        if table == 'salary':
            agg_col = 'base_salary'
        elif table == 'attendance':
            agg_col = 'attendance_id'
        else:
            # default to count
            agg_col = '*'
        if parsed['aggregate'] == 'count':
            q = f"SELECT COUNT({agg_col}) as result FROM {table}{where_sql}"
        else:
            q = f"SELECT {parsed['aggregate'].upper()}({agg_col}) as result FROM {table}{where_sql}"
        if parsed.get('limit'):
            q += f" LIMIT {parsed['limit']}"
        return q, params

    # build base select (handle join with departments if needed)
    join_sql = ""
    if any("departments.name" in w or 'department_name' in [f[0] for f in parsed['filters']] for w in where_clauses):
        join_sql = " JOIN departments ON employees.department_id = departments.department_id "

    # use employees.* default behavior or exact table
    if table == 'employees' and join_sql:
        q = f"SELECT {cols_sql} FROM employees {join_sql} {where_sql}"
    else:
        q = f"SELECT {cols_sql} FROM {table} {where_sql}"

    if parsed.get('order_by'):
        # very simple ordering on id column
        direction = "DESC" if parsed['order_by']=='desc' else "ASC"
        idcol = ALLOWED_COLUMNS[table][0]
        q += f" ORDER BY {idcol} {direction}"

    if parsed.get('limit'):
        q += f" LIMIT {parsed['limit']}"

    return q, params
