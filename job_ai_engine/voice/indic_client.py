"""Main environment client for the local IndicConformer worker."""
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError

class IndicUnavailable(Exception):
    pass

class IndicTranscriptionError(Exception):
    pass


def transcribe_indic(payload, language, base='http://127.0.0.1:8001'):
    if language not in ('te', 'hi'):
        raise ValueError('Select te or hi')
    request = Request(f'{base}/transcribe/{language}', data=payload,
                      headers={'Content-Type': 'application/octet-stream'}, method='POST')
    try:
        with urlopen(request, timeout=120) as response:
            result = json.load(response)
    except HTTPError as exc:
        if exc.code in (400, 413, 422):
            raise IndicTranscriptionError('Could not transcribe regional audio') from exc
        raise IndicUnavailable('Regional voice service unavailable') from exc
    except (OSError, ValueError) as exc:
        raise IndicUnavailable('Regional voice service unavailable') from exc
    if not isinstance(result, dict) or result.get('language') != language or not isinstance(result.get('transcript'), str):
        raise IndicUnavailable('Invalid regional voice service response')
    return result['transcript'], language
