"""Optional local voice transcription; pip install faster-whisper."""
import argparse
from faster_whisper import WhisperModel

def main():
    p=argparse.ArgumentParser(); p.add_argument('audio'); p.add_argument('--device',choices=['cpu','cuda'],default='cpu'); args=p.parse_args()
    model=WhisperModel('small',device=args.device,compute_type='int8' if args.device=='cpu' else 'int8_float16')
    segments,info=model.transcribe(args.audio,beam_size=3)
    print(' '.join(s.text.strip() for s in segments))
if __name__=='__main__': main()
