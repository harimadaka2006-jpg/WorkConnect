"""Trusted local IndicConformer worker; run using .indic_venv only."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
import json
import logging
from time import perf_counter

MODEL = 'ai4bharat/indic-conformer-600m-multilingual'
# The revision of the configuration that was downloaded in the user's test.
REVISION = '2a77d305038dfc502fd9464e7d028b90381976cb'
MAX_AUDIO = 10 * 1024 * 1024
MAX_SAMPLES = 30 * 16000


def load_transcriber():
    import av
    import numpy as np
    import torch
    from transformers import AutoModel
    print('Loading cached IndicConformer...', flush=True)
    t = perf_counter()
    model = AutoModel.from_pretrained(MODEL, revision=REVISION,
                                      trust_remote_code=True, local_files_only=True)
    model.eval()
    print(f'Model loaded in {perf_counter()-t:.2f}s', flush=True)

    def transcribe(payload, lang):
        resampler = av.AudioResampler(format='fltp', layout='mono', rate=16000)
        chunks = []
        samples = 0
        def append(frames):
            nonlocal samples
            for frame in frames:
                arr = frame.to_ndarray().reshape(-1)
                samples += arr.size
                if samples > MAX_SAMPLES:
                    raise ValueError('Recording exceeds 30 seconds')
                chunks.append(arr)
        with av.open(BytesIO(payload)) as container:
            for frame in container.decode(audio=0):
                append(resampler.resample(frame))
            append(resampler.resample(None))
        if not chunks or not samples:
            raise ValueError('No decoded audio')
        wav = torch.from_numpy(np.concatenate(chunks).astype(np.float32)).unsqueeze(0)
        with torch.inference_mode():
            text = model(wav, lang, 'rnnt')
        if not isinstance(text, str):
            raise TypeError('Unexpected transcription type')
        return text.strip()
    return transcribe


def make_handler(transcribe):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, data):
            body = json.dumps(data, ensure_ascii=False).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == '/health':
                self.reply(200, {'status': 'ok', 'model': 'IndicConformer', 'decoder': 'rnnt'})
            else:
                self.reply(404, {'error': 'Not found'})

        def do_POST(self):
            if self.path not in ('/transcribe/te', '/transcribe/hi'):
                self.reply(404, {'error': 'Not found'})
                return
            try:
                size = int(self.headers.get('Content-Length', '0'))
            except ValueError:
                size = 0
            if size <= 0 or size > MAX_AUDIO:
                self.reply(413 if size > MAX_AUDIO else 400, {'error': 'Invalid audio size'})
                return
            self.connection.settimeout(20)
            try:
                data = self.rfile.read(size)
                if len(data) != size:
                    raise ValueError('Incomplete audio')
                lang = self.path.rsplit('/', 1)[1]
                text = transcribe(data, lang)
                self.reply(200, {'transcript': text, 'language': lang})
            except Exception:
                logging.exception('Indic transcription failed')
                self.reply(422, {'error': 'Could not transcribe audio'})
    return Handler


if __name__ == '__main__':
    transcribe = load_transcriber()
    with HTTPServer(('127.0.0.1', 8001), make_handler(transcribe)) as server:
        print('IndicConformer ready: http://127.0.0.1:8001/health', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
