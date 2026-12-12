import argparse
from pathlib import Path
from time import perf_counter

import torch
import onnxruntime as ort
from transformers import AutoModel

MODEL = 'ai4bharat/indic-conformer-600m-multilingual'

ROOT = Path(__file__).resolve().parents[1]
SAMPLES_DIR = ROOT / "samples"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--telugu', default=str(SAMPLES_DIR / 'telugu.m4a'))
    parser.add_argument('--hindi', default=str(SAMPLES_DIR / 'hindi.m4a'))
    parser.add_argument('--decoder', choices=['ctc', 'rnnt', 'both'], default='both')
    args = parser.parse_args()
    samples = [('te', args.telugu, 'నాకు వ్యవసాయ పని కావాలి'),
               ('hi', args.hindi, 'मुझे खेती का काम चाहिए')]
    for _, path, _ in samples:
        if not Path(path).is_file():
            parser.error(f'Audio file missing: {path}')
    # PyAV decodes the same M4A recordings without a separate FFmpeg install.
    from av import open as av_open, AudioResampler
    import numpy as np

    def load_audio(path):
        resampler = AudioResampler(format='fltp', layout='mono', rate=16000)
        chunks = []
        with av_open(path) as container:
            for frame in container.decode(audio=0):
                chunks.extend(f.to_ndarray().reshape(-1) for f in resampler.resample(frame))
            chunks.extend(f.to_ndarray().reshape(-1) for f in resampler.resample(None))
        if not chunks:
            raise ValueError(f'No decoded audio: {path}')
        waveform = torch.from_numpy(np.concatenate(chunks).astype(np.float32)).unsqueeze(0)
        return waveform

    recordings = [(lang, load_audio(path), ref) for lang, path, ref in samples]
    print('ONNX providers:', ort.get_available_providers(), flush=True)
    print('Loading IndicConformer (first run may download model files)...', flush=True)
    start = perf_counter()
    model = AutoModel.from_pretrained(MODEL, trust_remote_code=True)
    model.eval()
    print(f'Model loaded in {perf_counter()-start:.2f}s', flush=True)
    decoders = ['ctc', 'rnnt'] if args.decoder == 'both' else [args.decoder]
    for lang, wav, ref in recordings:
        print(f'\nLanguage: {lang} | duration: {wav.shape[-1]/16000:.2f}s', flush=True)
        print('Reference (if spoken as instructed):', ref, flush=True)
        for decoder in decoders:
            start = perf_counter()
            with torch.inference_mode():
                text = model(wav, lang, decoder)
            print(f'{decoder.upper()} ({perf_counter()-start:.2f}s): {text}', flush=True)
    print('\nManually compare the spoken words, especially the occupation keyword. Language was selected, not detected.')


if __name__ == '__main__':
    main()
