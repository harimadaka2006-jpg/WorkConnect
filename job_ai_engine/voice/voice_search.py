"""Microphone or audio-file search using the existing occupation-aware engine."""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RATE = 16000


def transcribe(model, audio, language=None):
    segments, info = model.transcribe(audio, language=language, task='transcribe',
                                      beam_size=3, vad_filter=True,
                                      condition_on_previous_text=False)
    return ' '.join(s.text.strip() for s in segments if s.text.strip()), info.language


def search_text(searcher, text, k=5):
    from job_ai_engine.search.occupation_search import normalize, select
    query = normalize(text)
    if not query:
        return query, []
    return query, select(searcher, searcher.candidates(query), query, .01, k)


def record(seconds, device=None):
    import sounddevice as sd
    print(f'Speak now ({seconds:g} seconds)...', flush=True)
    samples = sd.rec(int(seconds * RATE), samplerate=RATE, channels=1,
                     dtype='float32', device=device, blocking=True)
    return samples.reshape(-1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--audio', type=Path, help='Search using an existing recording')
    p.add_argument('--seconds', type=float, default=5)
    p.add_argument('--language', choices=['auto', 'en', 'te', 'hi'], default='auto')
    p.add_argument('--input-device', type=int)
    p.add_argument('--list-devices', action='store_true')
    p.add_argument('--batch-size', type=int, default=4)
    p.add_argument('--k', type=int, default=5)
    a = p.parse_args()
    if a.list_devices:
        import sounddevice as sd
        print(sd.query_devices())
        return
    if not 1 <= a.seconds <= 30 or not 1 <= a.k <= 30 or a.batch_size < 1:
        p.error('Require seconds 1–30, k 1–30 and positive batch size')
    if a.audio is not None and not a.audio.is_file():
        p.error(f'Audio file not found: {a.audio}')
    from faster_whisper import WhisperModel
    from job_ai_engine.core.engine import JobEngine
    from job_ai_engine.search.rerank_search import RelevanceModel, RerankedSearch
    # Keep Whisper on CPU, reserving GPU memory for the existing search models.
    whisper = WhisperModel('small', device='cpu', compute_type='int8')
    e = JobEngine(str(ROOT / 'jobs.db'), min_similarity=.78)
    try:
        if not e.jobs:
            e.seed(ROOT / 'data/jobs.json')
        s = RerankedSearch(e, RelevanceModel(a.batch_size), 30)
        print(f'Search device: {s.scorer.device} | Jobs: {len(e.jobs)} | Whisper: CPU')
        while True:
            if a.audio is not None:
                audio = str(a.audio)
            else:
                command = input('\nEnter to record, or q to quit: ').strip().casefold()
                if command in {'q', 'quit', 'exit'}:
                    break
                try:
                    audio = record(a.seconds, a.input_device)
                except Exception as exc:
                    print(f'Microphone error: {exc}\nTry --list-devices and --input-device ID.')
                    continue
            text, language = transcribe(whisper, audio, None if a.language == 'auto' else a.language)
            print(f'Language: {language} | Transcript: {text or "(no speech detected)"}')
            if text:
                query, jobs = search_text(s, text, a.k)
                print('Normalized:', query)
                if not jobs:
                    print('No relevant jobs found.')
                for i, j in enumerate(jobs, 1):
                    print(f'{i}. {j["title"]} | INR {j["wage"]}/{j["wage_type"]} | BGE={j["reranker_score"]:.5f}')
            if a.audio is not None:
                break
    except KeyboardInterrupt:
        print('\nStopped.')
    finally:
        e.close()


if __name__ == '__main__':
    main()
