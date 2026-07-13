import os
import re
import numpy as np
from dotenv import load_dotenv
from pinecone import Pinecone
from groq import Groq

# Load environment variables (.env contains keys for Groq and Pinecone)
load_dotenv()

# Initialize API clients
PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if not PINECONE_API_KEY or not GROQ_API_KEY:
    raise ValueError("Please configure PINECONE_API_KEY and GROQ_API_KEY in your .env file.")

pc = Pinecone(api_key=PINECONE_API_KEY)
groq_client = Groq(api_key=GROQ_API_KEY)

# Configurations
EMBED_MODEL = "llama-text-embed-v2"
LLM_MODEL = "llama-3.3-70b-versatile"
DOC_PATH = "knowledge_base.md"

def load_and_chunk_document(filepath):
    """
    Reads the markdown document and splits it into logical slide chunks.
    We split on the '---' divider which separates each slide in knowledge_base.md.
    """
    print(f"[1/4] Loading and chunking document: {filepath}...")
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Source document '{filepath}' not found. Please create it first.")
        
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Split the document by '---' slide divider
    raw_chunks = content.split("---")
    
    chunks = []
    for chunk in raw_chunks:
        cleaned = chunk.strip()
        if cleaned:
            # We want to make sure the chunk has enough informative content
            chunks.append(cleaned)
            
    print(f"      Successfully extracted {len(chunks)} slide chunks.")
    return chunks

def get_embeddings(texts, is_query=False):
    """
    Generates embeddings using Pinecone's serverless inference API.
    We use input_type='query' for questions, and 'passage' for documents.
    """
    input_type = "query" if is_query else "passage"
    
    # Pinecone embed API accepts a list of texts and returns their vector representations
    response = pc.inference.embed(
        model=EMBED_MODEL,
        inputs=texts,
        parameters={"input_type": input_type}
    )
    
    # Extract the vectors (each is a list of 1024 floats)
    embeddings = [item.values for item in response.data]
    return embeddings

def cosine_similarity(vec1, vec2):
    """
    Calculates the cosine similarity between two vectors.
    Formula: (A . B) / (||A|| * ||B||)
    """
    a = np.array(vec1)
    b = np.array(vec2)
    dot_product = np.dot(a, b)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(dot_product / (norm_a * norm_b))

def retrieve_relevant_chunks(query, chunks, chunk_embeddings, top_k=2):
    """
    Retrieves the top_k most similar chunks for a given user query.
    1. Embeds the user query.
    2. Computes similarity against all document chunk embeddings.
    3. Sorts and returns the best matches.
    """
    print(f"\n[2/4] Embedding query: '{query}'...")
    query_embedding = get_embeddings([query], is_query=True)[0]
    
    print("[3/4] Running vector search (Cosine Similarity) in-memory...")
    scored_chunks = []
    for idx, (chunk, chunk_emb) in enumerate(zip(chunks, chunk_embeddings)):
        score = cosine_similarity(query_embedding, chunk_emb)
        scored_chunks.append((score, chunk, idx + 1))
    
    # Sort chunks by similarity score in descending order
    scored_chunks.sort(key=lambda x: x[0], reverse=True)
    
    # Select top_k matches
    top_matches = scored_chunks[:top_k]
    return top_matches

def generate_answer(query, retrieved_chunks):
    """
    Augments the LLM prompt with retrieved context and asks it to generate an answer.
    """
    print("[4/4] Sending context and query to Groq LLM...")
    
    # Format the retrieved chunks as context
    context = "\n\n---\n\n".join([f"Source Slide {idx}:\n{text}" for score, text, idx in retrieved_chunks])
    
    # System prompt forces the model to answer based ONLY on the context provided
    system_prompt = (
        "You are a helpful assistant specialized in teaching API architecture. "
        "Use the provided context slides to answer the user's question. "
        "If the answer cannot be found in the context, say: 'I do not have information about that in the provided slides.' "
        "Do not invent facts outside the context."
    )
    
    # User prompt containing context and query
    user_prompt = f"""Use the following slides context to answer the question.

CONTEXT SLIDES:
{context}

QUESTION:
{query}

ANSWER:"""

    response = groq_client.chat.completions.create(
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        model=LLM_MODEL,
        temperature=0.2, # Low temperature for factual, deterministic answers
    )
    
    answer = response.choices[0].message.content
    return answer

def main():
    print("==================================================")
    print("         BASIC RAG CHATBOT: APIs DECODED          ")
    print("==================================================")
    
    # 1. Load and chunk documents
    chunks = load_and_chunk_document(DOC_PATH)
    
    # 2. Pre-compute embeddings for all chunks (our "Vector DB" creation)
    print("\nGenerating embeddings for all document chunks. Please wait...")
    # We do them in one batch to be efficient
    chunk_embeddings = get_embeddings(chunks)
    print(f"Successfully generated {len(chunk_embeddings)} embeddings (Dim: {len(chunk_embeddings[0])}).")
    print("Vector database is ready in-memory!")
    print("==================================================")
    
    # 3. Interactive chat loop
    while True:
        try:
            query = input("\nAsk a question about APIs (or type 'exit' to quit): ").strip()
            if not query:
                continue
            if query.lower() in ['exit', 'quit']:
                print("Goodbye!")
                break
                
            # Retrieve relevant chunks
            matches = retrieve_relevant_chunks(query, chunks, chunk_embeddings, top_k=2)
            
            # Print search results for educational insight
            print("\n--- RETRIEVED SOURCES ---")
            for score, text, slide_num in matches:
                # Preview first 100 chars of matching chunk
                preview = text.replace('\n', ' ')[:100] + '...'
                print(f"* Slide {slide_num} (Similarity: {score:.4f}): {preview}")
            print("-------------------------")
            
            # Generate answer
            answer = generate_answer(query, matches)
            
            print("\n--- ANSWER ---")
            print(answer)
            print("--------------")
            
        except KeyboardInterrupt:
            print("\nGoodbye!")
            break
        except Exception as e:
            print(f"\nAn error occurred: {e}")

if __name__ == "__main__":
    main()
