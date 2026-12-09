"""Explicit single-request greeting check, never run on Save."""

import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

specs = [
    ('MiniMax', 'minimax', 'MiniMax-M2.7', 'https://api.minimax.io/v1/chat/completions'),
    ('OpenAI', 'openai', 'gpt-4.1-nano', 'https://api.openai.com/v1/chat/completions'),
    ('Groq', 'groq', 'openai/gpt-oss-20b', 'https://api.groq.com/openai/v1/chat/completions'),
    ('Gemini', 'gemini_live', 'gemini-3.1-flash-lite', 'https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent'),
]
def _run(spec, get_key, message, coding_draft):
    name, pid, model, url = spec
    try:
        key = get_key(pid)
    except OSError:
        return name, 'credential store unavailable'
    except Exception:
        return name, 'could not read saved credential'
    if not key:
        return name, 'no saved key'
    headers = {'Content-Type': 'application/json'}
    if pid == 'gemini_live':
        headers['x-goog-api-key'] = key
        body = {'contents':[{'parts':[{'text':message}]}], 'generationConfig':{'maxOutputTokens':64}}
    else:
        headers['Authorization'] = 'Bearer ' + key
        body = {'model':model,'messages':[{'role':'user','content':message}]}
        if pid == 'groq':
            body.update(max_completion_tokens=1536 if coding_draft else 192,reasoning_effort='low')
        else:
            body['max_tokens'] = 1536 if coding_draft else (96 if pid == 'openai' else 256)
    request = Request(url, data=json.dumps(body).encode(),headers=headers,method='POST')
    def classify(status, data):
        e = data.get('error', {})
        e = e if isinstance(e, dict) else {}
        tags = {str(e.get('code','')),str(e.get('type','')),str(e.get('status',''))}
        if 'insufficient_quota' in tags or status == 402:
            return 'billing or quota blocked'
        if status == 401 or tags & {'invalid_api_key','UNAUTHENTICATED'} or any(isinstance(x,dict) and x.get('reason')=='API_KEY_INVALID' for x in (e.get('details') or [])):
            return 'key rejected'
        if status == 403:
            return 'permission denied; key status unconfirmed'
        if status == 429:
            return 'quota or rate limit'
        if status >= 500:
            return 'provider service error (HTTP ' + str(status) + ')'
        if status == 404 or 'model_not_found' in tags:
            return 'model unavailable'
        return 'request rejected (HTTP ' + str(status) + ')'
    try:
        opener = build_opener(ProxyHandler({}), NoRedirect())
        with opener.open(request,timeout=18) as response:
            data=json.loads(response.read(65536))
        if not isinstance(data,dict):
            return name,'response not recognized'
        base = data.get('base_resp') or {}
        if base.get('status_code',0):
            return name, 'provider rejected request (code ' + (str(base['status_code']) if isinstance(base['status_code'],int) else 'unknown') + ')'
        if data.get('error'):
            return name, classify(200,data)
        if pid == 'gemini_live':
            answer = ' '.join(p.get('text','') for c in data.get('candidates',[]) for p in c.get('content',{}).get('parts',[]) if not p.get('thought'))
        else:
            answer = data['choices'][0]['message'].get('content') or ''
        # MiniMax can include reasoning markup in the content field.
        answer = re.sub(r'<think>.*?(?:</think>|$)', '', answer, flags=re.IGNORECASE | re.DOTALL)
        if answer.strip():
            safe = answer.replace(key, '[redacted]').strip()
            if coding_draft:
                if data['choices'][0].get('finish_reason') == 'length':
                    return name, 'incomplete draft (output limit)', safe[:8000]
                return name, 'Draft received' if len(safe) <= 8000 else 'incomplete draft (preview limit)', safe[:8000]
            clean = ' '.join(safe.split())
            return name, 'Active', clean[:180]
        return name,'accepted but returned no text'
    except HTTPError as exc:
        try:
            data=json.loads(exc.read(65536))
            if not isinstance(data,dict):
                data={}
            return name,classify(exc.code,data)
        except Exception:
            return name,classify(exc.code,{})
    except (TimeoutError,URLError):
        return name,'network failure or timeout; not retried'
    except Exception:
        return name,'response not verified'

def probe_provider_reply(provider_id, get_key, message='Hi', *, coding_draft=False):
    if not isinstance(message, str) or not message.strip() or len(message) > (3000 if coding_draft else 160):
        return {'status': 'Enter a test message of 1–160 characters', 'model': None, 'reply': None}
    spec = next((row for row in specs if row[1] == provider_id), None)
    if spec is None:
        return {'status': 'unsupported provider', 'model': None, 'reply': None}
    result = _run(spec, get_key, message.strip(), coding_draft)
    return {'status': result[1], 'model': spec[2], 'reply': result[2] if len(result) > 2 else None}
