# RAG-CHAT-BOT

# API Decoded: RAG Chatbot

An educational **Retrieval-Augmented Generation (RAG)** chatbot built from scratch to query and learn from a slide presentation about API architecture (*APIs Decoded: From Request to Response*).

This project demonstrates the core mathematics and pipeline design of RAG without complex vector database setups, implementing a custom in-memory vector store and cosine similarity search.

---

##  RAG Pipeline Architecture

A Retrieval-Augmented Generation system uses external files to answer user questions factually, avoiding model hallucinations. It operates in 4 main steps:

```mermaid
graph TD
    A[knowledge_base.md] -->|1. Split by Slide ---| B(Text Chunks)
    B -->|2. Pinecone Embed API| C(1024-Dim Vectors)
    D[User Question] -->|Pinecone Embed API| E(Query Vector)
    C -.->|3. In-Memory Cosine Similarity| F(Retrieve Top 2 Slides)
    E -.->|3. In-Memory Cosine Similarity| F
    F -->|4. Augment Prompt Context| G(Groq Llama 3.3 LLM)
    D --> G
    G -->|Generate Factual Answer| H[Final User Response]
