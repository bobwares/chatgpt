"""Typed run-local configuration. Caller supplies live Google Sheets value rows."""
import re
from types import MappingProxyType
from urllib.parse import quote_plus, urlsplit
from zoneinfo import ZoneInfo

BOOTSTRAP_ID = '1Wo9NsbfVrlFCxeTNX5gW7ZRPHOt3WG1GEZ-dUGJgMq8'
BOOTSTRAP_SHEET = 'Environment Variables'
KEY_TYPES = {**dict.fromkeys(['WARFLIX_HOST','IMDB_HOST','GOOGLE_DRIVE_HOST','GOOGLE_SHEETS_HOST'],'URL'), **dict.fromkeys(['WARFLIX_SEARCH_PATH','IMDB_TITLE_PATH','IMDB_PERSON_PATH','IMDB_SEARCH_PATH','MOVIE_RATINGS_ID','RESPONSE_TEMPLATE_ID','RESPONSE_TEMPLATE_NAME','TIME_ZONE']+['SHEET_'+x for x in ['MOVIES','SERIES','FUTURE_WATCH','EXCLUSIONS','PREFERENCES','WORKFLOW','REFERENCE_LOG','SERIES_TASTE_PROFILE']],'String'), **dict.fromkeys(['DEFAULT_RECOMMENDATION_COUNT','CANDIDATE_POOL_MULTIPLIER','MINIMUM_EVIDENCE_COVERAGE','PREDICTED_RATING_MARGIN','POSTER_WIDTH_PX']+['RATING_THRESHOLD_'+x for x in ['GREAT','GOOD','OK','POOR','BAD']],'Integer'), **dict.fromkeys(['REFERENCE_LOG_ENABLED','DEBUG_ENABLED'],'Boolean')}

def _parse(value, kind):
    if kind == 'Boolean':
        if isinstance(value,bool): return value
        if isinstance(value,str) and value.upper() in ('TRUE','FALSE'): return value.upper()=='TRUE'
    elif kind == 'Integer':
        if type(value) is int: return value
        if type(value) is float and value.is_integer(): return int(value)
        if isinstance(value,str) and re.fullmatch(r'-?\d+',value): return int(value)
    elif kind in ('String','URL') and isinstance(value,str) and value.strip():
        return value.strip()
    raise ValueError(f'Invalid {kind} value: {value!r}')

def getEnvironmentVariables(rows, worksheet_names=None):
    """Parse a fresh header-bearing matrix read through the host Sheets connector."""
    if not rows: raise ValueError('Environment Variables is empty')
    headers=[str(v).strip().upper() for v in rows[0]]
    cols={k:headers.index(k) for k in ('VARIABLE','VALUE','DATA_TYPE','REQUIRED')}
    env={}
    for row in rows[1:]:
        if not row or not any(v is not None and v != '' for v in row): continue
        if len(row)<=max(cols.values()): raise ValueError('Incomplete configuration row')
        key=str(row[cols['VARIABLE']]).strip()
        if not re.fullmatch(r'[A-Z][A-Z0-9_]*',key) or key in env: raise ValueError(f'Invalid or duplicate key: {key}')
        kind=row[cols['DATA_TYPE']]
        if key in KEY_TYPES and kind != KEY_TYPES[key]: raise ValueError(f'Wrong declared type for {key}')
        required=_parse(row[cols['REQUIRED']],'Boolean')
        value=row[cols['VALUE']]
        if value is None or value=='':
            if required or key in KEY_TYPES: raise ValueError(f'Missing {key}')
            continue
        env[key]=_parse(value,kind)
    validateEnvironmentVariables(env,worksheet_names)
    return MappingProxyType(env)

def getEnvironmentVariable(name, env):
    if name not in env: raise KeyError(f'Missing environment variable {name}')
    return env[name]

def validateEnvironmentVariables(env, worksheet_names=None):
    missing=set(KEY_TYPES)-set(env)
    if missing: raise ValueError('Missing configuration: '+', '.join(sorted(missing)))
    for key,kind in KEY_TYPES.items():
        if type(_parse(env[key],kind)) is not type(env[key]): raise ValueError(f'Unparsed value for {key}')
        if kind=='URL':
            url=urlsplit(env[key]); allowed='/spreadsheets' if key=='GOOGLE_SHEETS_HOST' else ''
            if url.scheme!='https' or not url.hostname or url.username or url.password or url.query or url.fragment or url.path!=allowed or any(c.isspace() for c in env[key]): raise ValueError(f'Invalid base URL: {key}')
    for key in ('WARFLIX_SEARCH_PATH','IMDB_SEARCH_PATH','IMDB_TITLE_PATH','IMDB_PERSON_PATH'):
        v=env[key]
        if not v.startswith('/') or v.startswith('//') or '#' in v or any(c.isspace() for c in v): raise ValueError(f'Invalid path: {key}')
        if key.endswith('SEARCH_PATH') and not v.endswith('?q='): raise ValueError(f'Invalid query prefix: {key}')
        if not key.endswith('SEARCH_PATH') and (not v.endswith('/') or '?' in v): raise ValueError(f'Invalid ID path: {key}')
    if env['MOVIE_RATINGS_ID']!=BOOTSTRAP_ID: raise ValueError('Workbook ID differs from bootstrap')
    if not re.fullmatch(r'[A-Za-z0-9_-]+',env['RESPONSE_TEMPLATE_ID']) or not env['RESPONSE_TEMPLATE_NAME'].endswith('.md'): raise ValueError('Invalid template identity')
    for k in ('DEFAULT_RECOMMENDATION_COUNT','CANDIDATE_POOL_MULTIPLIER','POSTER_WIDTH_PX'):
        if env[k]<=0: raise ValueError(f'{k} must be positive')
    if not 0<=env['MINIMUM_EVIDENCE_COVERAGE']<=100: raise ValueError('Invalid coverage')
    margin=env['PREDICTED_RATING_MARGIN']; bands=[env['RATING_THRESHOLD_'+x] for x in ('GREAT','GOOD','OK','POOR','BAD')]
    if not 0<=margin<=100 or not all(0<=x<=100 for x in bands) or any(a-b<=2*margin for a,b in zip(bands,bands[1:])): raise ValueError('Rating bands overlap or are unordered')
    if env['REFERENCE_LOG_ENABLED'] is not True: raise ValueError('Audit logging is mandatory')
    ZoneInfo(env['TIME_ZONE'])
    names=[v for k,v in env.items() if k.startswith('SHEET_')]
    if len(names)!=len(set(names)) or (worksheet_names is not None and not set(names)<=set(worksheet_names)): raise ValueError('Invalid worksheet role mapping')
    return True

def getWarflixSearchURL(title, env):
    if not isinstance(title,str) or not title.strip(): raise ValueError('Title required')
    return env['WARFLIX_HOST']+env['WARFLIX_SEARCH_PATH']+quote_plus(title.strip().lower())

def getIMDbTitleURL(imdbID, env):
    if not re.fullmatch(r'tt\d+',imdbID): raise ValueError('Invalid IMDb title ID')
    return env['IMDB_HOST']+env['IMDB_TITLE_PATH']+imdbID+'/'

def getIMDbPersonURL(personID, env):
    if not re.fullmatch(r'nm\d+',personID): raise ValueError('Invalid IMDb person ID')
    return env['IMDB_HOST']+env['IMDB_PERSON_PATH']+personID+'/'

def getIMDbSearchURL(query, env, person=False):
    if not isinstance(query,str) or not query.strip(): raise ValueError('Search query required')
    return env['IMDB_HOST']+env['IMDB_SEARCH_PATH']+quote_plus(query.strip())+('&s=nm' if person else '')
