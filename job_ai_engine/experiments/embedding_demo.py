# import torch
#
# print("PyTorch:", torch.__version__)
# print("CUDA version:", torch.version.cuda)
# print("CUDA available:", torch.cuda.is_available())
#
# if torch.cuda.is_available():
#     print("GPU:", torch.cuda.get_device_name(0))
#
#     vram = torch.cuda.get_device_properties(0).total_memory
#     print("VRAM:", round(vram / 1024**3, 2), "GB")
#
#     a = torch.rand(1000, 1000, device="cuda")
#     b = torch.rand(1000, 1000, device="cuda")
#
#     c = a @ b
#
#     print("Computation device:", c.device)
import torch
from sentence_transformers import SentenceTransformer

device = "cuda" if torch.cuda.is_available() else "cpu"

model = SentenceTransformer(
    "intfloat/multilingual-e5-small",
    device=device
)

print("Model device:", model.device)

jobs = [
    "passage: Workers required for paddy harvesting",
    "passage: Construction workers for bricklaying",
    "passage: Helpers required for crop planting",
    "passage: Electrician needed for house wiring",
    "passage: House cleaning and cooking work"
]

job_embeddings = model.encode(
    jobs,
    normalize_embeddings=True,
    convert_to_tensor=True
)

query = "query: I want agriculture work"

query_embedding = model.encode(
    query,
    normalize_embeddings=True,
    convert_to_tensor=True
)

scores = job_embeddings @ query_embedding

indices = torch.argsort(scores, descending=True)

print("\nEmbedding shape:", job_embeddings.shape)

print("\nSearch Results:")

for i in indices.tolist():
    print(f"{jobs[i][9:]}: {scores[i].item():.4f}")

print(
    "\nGPU memory allocated:",
    round(torch.cuda.memory_allocated() / 1024**2, 2),
    "MB"
)