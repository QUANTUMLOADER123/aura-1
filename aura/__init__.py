"""Aura — компактная языковая модель, обучаемая с нуля.

Модули:
    tokenizer  — BPE-токенизатор (обучение и кодирование)
    model      — decoder-only Transformer (Llama-подобный, RoPE, RMSNorm, SwiGLU, GQA)
    data       — подготовка корпуса и упаковка токенов в шарды
    train      — цикл обучения (bf16/fp16, gradient accumulation, EMA градиентов, resume)
    rag        — retrieval-augmented generation: база знаний, BM25 + dense, гибридный поиск
    chat       — сборка контекста: персона, память диалога, RAG, генерация
"""
__version__ = "1.0.0"
