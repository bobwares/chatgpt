"""Deterministic candidate evidence checks; host retrieves public source records."""
import re, unicodedata
from datetime import date
from orchestrator import require, identity, metadata, in_scope, Blocked, number

def norm(s):
    s=unicodedata.normalize('NFKD',str(s)).casefold()
    return ''.join(c for c in s if c.isalnum() and not unicodedata.combining(c))

def history_match(m, rules):
    titles={norm(m['title']),*(norm(a) for a in m.get('aliases',[]))}
    for rows in rules.get('history_records',{}).values():
        for row in rows:
            title=row.get('title') or ''
            if title.startswith('=HYPERLINK'):
                parts=re.findall(r'"([^\"]*)"',title); title=parts[-1] if len(parts)>1 else title
            if norm(title) not in titles: continue
            # Same known ID already screened. For title-only/ambiguous rows, fail conservatively.
            y=row.get('year')
            try: same_year=int(float(y))==int(m['year'])
            except (ValueError,TypeError): same_year=True
            if same_year: return True
    return False

def fit_sentences(value):
    """Conservative sentence-boundary check; semantic quality still needs host evidence."""
    if not isinstance(value,str): return []
    text=' '.join(value.split())
    # Decimal points, initials, and common abbreviations are not sentence ends.
    text=re.sub(r'(?<=\d)\.(?=\d)', '\u2024', text)
    text=re.sub(r'\b(?:Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|vs|etc)\.',lambda m:m.group().replace('.','\u2024'),text,flags=re.I)
    text=re.sub(r'\b(?:[A-Z]\.){1,}(?=\s*[A-Z])',lambda m:m.group().replace('.','\u2024'),text)
    chunks=re.findall(r'[^.!?]+[.!?]+["”’\)]*(?=\s|$)',text)
    distinct={}
    for part in chunks:
        part=part.strip(); words=re.findall(r"\b[\w]+(?:['’][\w]+)?\b",part)
        if len(words)>=3:
            distinct.setdefault(' '.join(words).casefold(),part)
    return list(distinct.values())

def validate_fit_reason(value):
    require(len(fit_sentences(value))>=5,'FIT_REASON_TOO_SHORT:minimum_5_distinct_sentences')

def validate_movie(m, candidate, request, rules):
    require(identity(m)==identity(candidate),'IDENTITY_CHANGED')
    require(in_scope(m,request),'VERIFIED_OUT_OF_SCOPE')
    metadata(m)
    genre=request.get('genre')
    if genre:
        require(isinstance(genre,str),'INVALID_REQUEST_GENRE')
        require(any(norm(g)==norm(genre) for g in m['genres']),'GENRE_MISMATCH')
    if request.get('profanity')=='none':
        evidence=m.get('profanity_evidence') or {}
        require(evidence.get('sources') and evidence.get('detail') and evidence.get('scope')=='dialogue','PROFANITY_UNVERIFIED')
        require(evidence.get('status') in ('none','present','unknown'),'PROFANITY_UNVERIFIED')
        require(evidence['status']!='present','PROFANITY_PRESENT')
        require(evidence['status']=='none','PROFANITY_UNVERIFIED')
    validate_fit_reason(m['fit_reason'])
    require(0<number(m['imdb_rating'])<=10,'INVALID_IMDB_RATING')
    require(isinstance(m['genres'],list) and all(isinstance(g,str) and g.strip() for g in m['genres']),'INVALID_GENRES')
    require(isinstance(m['runtime'],int) and m['runtime']>0,'INVALID_RUNTIME')
    require(isinstance(m.get('director_url'),str) and m['director_url'].startswith('https://www.imdb.com/'),'MISSING_DIRECTOR_LINK')
    require(isinstance(m.get('cast_urls'),list) and len(m['cast_urls'])==len(m['cast']) and all(isinstance(u,str) and u.startswith('https://www.imdb.com/') for u in m['cast_urls']),'MISSING_CAST_LINK')
    if history_match(m,rules): raise Blocked('HISTORY_TITLE_COLLISION')
    release=m.get('release_evidence') or {}
    require(release.get('sources') and release.get('date'),'RELEASE_DATE_UNVERIFIED')
    try: released=date.fromisoformat(release['date']); asof=date.fromisoformat(request['as_of'])
    except (ValueError,KeyError,TypeError): raise Blocked('RELEASE_DATE_UNVERIFIED')
    require(released<=asof,'NOT_YET_RELEASED')
    validate_cast(m,rules)
    langs=m.get('language_evidence') or {}; require(langs.get('sources') and langs.get('primary_languages'),'LANGUAGE_UNVERIFIED')
    for row in rules.get('non_title_exclusions',[]):
        if len(row)>1 and str(row[0]).casefold()=='language' and 'chinese' in str(row[1]).casefold():
            require(not any(any(t in norm(l) for t in ('chinese','mandarin','cantonese','hakka','hokkien')) for l in langs['primary_languages']),'EXCLUDED_LANGUAGE:'+str(row[1]))
    require(m.get('hard_rules_cleared') is True and m.get('exclusion_evidence'),'OTHER_RULES_UNRESOLVED')
    return m

def validate_cast(m,rules):
    credits=m.get('credit_evidence') or {}; lists=credits.get('lists') or []
    require(isinstance(lists,list) and lists,'FULL_CAST_UNAVAILABLE')
    complete=[]; all_names=set(norm(n) for n in m['cast'])
    for item in lists:
        names=item.get('names') or []; expected=item.get('reported_count')
        require(isinstance(names,list) and all(isinstance(n,str) and n.strip() for n in names) and item.get('source') and item.get('provider'),'INVALID_CREDIT_EVIDENCE')
        ns={norm(n) for n in names}; all_names.update(ns)
        if item.get('scope')=='full_cast' and item.get('boundary_verified') is True and (expected is None or (type(expected) is int and expected==len(names))) and names:
            complete.append(item)
    for row in rules.get('non_title_exclusions',[]):
        if len(row)>1 and str(row[0]).casefold()=='actor' and norm(row[1]) in all_names:
            raise Blocked('EXCLUDED_ACTOR:'+str(row[1]))
    require(complete,'FULL_CAST_UNAVAILABLE')
    # IMDb full list preferred; fallback requires two retrieved full-list sources,
    # cross-check principal names and targeted excluded-actor evidence. No claim of exhaustive uncredited credits.
    imdb=any(x.get('provider')=='IMDb' for x in complete)
    require(all(norm(n) in set().union(*(set(map(norm,x['names'])) for x in complete)) for n in m['cast']),'CAST_SOURCE_CONFLICT')
    if not imdb:
        require(len({x.get('provider') for x in complete if x.get('provider')})>=2,'CAST_FALLBACK_NEEDS_CORROBORATION')
        checks=credits.get('actor_checks') or {}
        for row in rules.get('non_title_exclusions',[]):
            if len(row)>1 and str(row[0]).casefold()=='actor':
                check=checks.get(row[1]) or {}; require(check.get('sources') and check.get('status') in ('no_match','match'),'ACTOR_CHECK_UNRESOLVED:'+str(row[1]))
                require(check['status']!='match','EXCLUDED_ACTOR:'+str(row[1]))
    return {'published_cast_count':max(len(x['names']) for x in complete),'providers':sorted({x['provider'] for x in complete})}

TERMINAL=('GENRE_MISMATCH','PROFANITY_PRESENT','EXCLUDED_ACTOR','EXCLUDED_LANGUAGE','HISTORY_TITLE_COLLISION','NOT_YET_RELEASED','VERIFIED_OUT_OF_SCOPE','IDENTITY_CHANGED','CONFIRMED_EXCLUSION')
def terminal(code): return any(code==x or code.startswith(x+':') for x in TERMINAL)
