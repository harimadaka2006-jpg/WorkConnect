"""Compare Whisper models on the same local recordings without changing the API."""
import argparse
import gc
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLES_DIR = ROOT / "samples"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--telugu', type=Path, default=SAMPLES_DIR / 'telugu.m4a')
    parser.add_argument('--hindi', type=Path, default=SAMPLES_DIR / 'hindi.m4a')
    parser.add_argument('--models', nargs='+', default=['small', 'medium'], choices=['small', 'medium', 'large-v3'])
    parser.add_argument('--no-vad', action='store_true', help='Disable silence filtering for a separate experiment')
    args = parser.parse_args()
    cases = [('te', args.telugu, 'నాకు వ్యవసాయ పని కావాలి'), ('hi', args.hindi, 'मुझे खेती का काम चाहिए')]
    for _, path, _ in cases:
        if not path.is_file():
            parser.error(f'Audio file not found: {path}')
    from faster_whisper import WhisperModel
    from faster_whisper.audio import decode_audio
    recordings = [(lang, decode_audio(str(path)), reference) for lang, path, reference in cases]
    for lang, audio, _ in recordings:
        if not len(audio):
            parser.error(f'Empty decoded recording: {lang}')
        print(f'{lang} recording duration: {len(audio)/16000:.2f} seconds', flush=True)
    for size in args.models:
        print(f'\nLoading {size} on CPU (INT8)...', flush=True)
        model = WhisperModel(size, device='cpu', compute_type='int8')
        for lang, audio, reference in recordings:
            start = time.perf_counter()
            segments, info = model.transcribe(audio, language=lang, task='transcribe', beam_size=3,
                                              vad_filter=not args.no_vad, condition_on_previous_text=False)
            text = ' '.join(s.text.strip() for s in segments if s.text.strip())
            print(f'[{size} | {lang} | {time.perf_counter()-start:.2f}s]')
            print(f'Reference (if spoken as instructed): {reference}')
            print(f'Transcript: {text or "(no speech detected)"}')
        del model
        gc.collect()
    print('\nCompare the actual words with your recordings; a forced language is not a detection test.')


if __name__ == '__main__':
    main()
