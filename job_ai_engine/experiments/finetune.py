"""Optional supervised retrieval fine-tuning on YOUR labelled JSONL data."""
import argparse,json
from pathlib import Path
import torch
from datasets import Dataset
from sentence_transformers import SentenceTransformer, SentenceTransformerTrainer, SentenceTransformerTrainingArguments
from sentence_transformers.sentence_transformer import losses
from sentence_transformers.sentence_transformer.training_args import BatchSamplers
ROOT = Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser(); p.add_argument('train_jsonl'); p.add_argument('validation_jsonl'); p.add_argument('--out', default=str(ROOT / 'models' / 'job-e5')); p.add_argument('--batch',type=int,default=8); args=p.parse_args()
    def load(path):
        rows=[json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]
        if len(rows)<2: raise ValueError('Need at least two labelled rows; real training needs many more')
        return Dataset.from_list([{'anchor':'query: '+r['query'],'positive':'passage: '+r['positive'],'negative':'passage: '+r['negative']} for r in rows])
    train=load(args.train_jsonl); val=load(args.validation_jsonl)
    model=SentenceTransformer('intfloat/multilingual-e5-small'); model.max_seq_length=192
    loss=losses.MultipleNegativesRankingLoss(model)
    settings=SentenceTransformerTrainingArguments(output_dir=args.out,num_train_epochs=2,per_device_train_batch_size=args.batch,per_device_eval_batch_size=args.batch,gradient_accumulation_steps=2,learning_rate=2e-5,warmup_ratio=.1,fp16=torch.cuda.is_available(),batch_sampler=BatchSamplers.NO_DUPLICATES,eval_strategy='epoch',save_strategy='epoch',report_to='none',dataloader_num_workers=0)
    trainer=SentenceTransformerTrainer(model=model,args=settings,train_dataset=train,eval_dataset=val,loss=loss)
    trainer.train(); model.save_pretrained(args.out)
if __name__=='__main__': main()
