import os
import streamlit as st
import numpy as np
from dotenv import load_dotenv
from pinecone import Pinecone
from groq import Groq

# Set page config for a premium and clean layout
st.set_page_config(
    page_title="API Decoded - RAG Chatbot",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS to elevate styling
st.markdown("""
<style>
    .reportview-container {
        background: #0f1116;
    }
    .sidebar .sidebar-content {
        background: #161920;
    }
    .stHeading h1, .stHeading h2, .stHeading h3 {
        color: #e2e8f0;
    }
    .retrieved-card {
        background-color: #1e293b;
        padding: 15px;
        border-radius: 8px;
        border-left: 5px solid #3b82f6;
        margin-bottom: 12px;
        color: #f1f5f9;
    }
    .score-badge {
        background-color: #3b82f6;
        color: white;
        padding: 2px 8px;
        border-radius: 12px;
        font-size: 0.8em;
        font-weight: bold;
        float: right;
    }
</style>
""", unsafe_allow_html=True)

# Load env keys
load_dotenv()

# Initialize APIs (Cached so we don't recreate them every rerun)
@st.cache_resource
def get_clients():
    pin_key = os.getenv("PINECONE_API_KEY")
    groq_key = os.getenv("GROQ_API_KEY")
    if not pin_key or not groq_key:
        st.error("Missing API Keys! Please check your .env file.")
        st.stop()
    return Pinecone(api_key=pin_key), Groq(api_key=groq_key)

try:
    pc, groq_client = get_clients()
except Exception as e:
    st.error(f"Error initializing clients: {e}")
    st.stop()

# Configs
EMBED_MODEL = "llama-text-embed-v2"
LLM_MODEL = "llama-3.3-70b-versatile"
DOC_PATH = "knowledge_base.md"

# Load & Chunk data (Cached)
@st.cache_data
def load_data():
    if not os.path.exists(DOC_PATH):
        return []
    with open(DOC_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    raw_chunks = content.split("---")
    return [c.strip() for c in raw_chunks if c.strip()]

# Generate embeddings for the document chunks (Cached)
@st.cache_data
def get_document_embeddings(chunks):
    # Call Pinecone embed API for all chunks in one batch
    response = pc.inference.embed(
        model=EMBED_MODEL,
        inputs=chunks,
        parameters={"input_type": "passage"}
    )
    return [item.values for item in response.data]

def cosine_similarity(a, b):
    dot_product = np.dot(a, b)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(dot_product / (norm_a * norm_b))

# Main RAG logic
def search_vector_store(query, chunks, chunk_embeddings, top_k=2):
    # Embed the query
    res = pc.inference.embed(
        model=EMBED_MODEL,
        inputs=[query],
        parameters={"input_type": "query"}
    )
    query_emb = res.data[0].values
    
    # Calculate similarity
    scored = []
    for idx, (chunk, emb) in enumerate(zip(chunks, chunk_embeddings)):
        score = cosine_similarity(query_emb, emb)
        scored.append((score, chunk, idx + 1))
    
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[:top_k]

def generate_llm_response(query, retrieved):
    context = "\n\n---\n\n".join([f"Source Slide {idx}:\n{text}" for score, text, idx in retrieved])
    
    system_prompt = (
        "You are a helpful assistant specialized in teaching API architecture. "
        "Use the provided context slides to answer the user's question. "
        "If the answer cannot be found in the context, say: 'I do not have information about that in the provided slides.' "
        "Do not invent facts outside the context."
    )
    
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
        temperature=0.2,
    )
    return response.choices[0].message.content

# Loading state
chunks = load_data()
if not chunks:
    st.error("No knowledge source found! Please make sure knowledge_base.md is present.")
    st.stop()

with st.spinner("Generating document embeddings... (Cached after first load)"):
    chunk_embeddings = get_document_embeddings(chunks)

# Header UI
st.title("🤖 API Decoded RAG Chatbot")
st.markdown("This chatbot uses **Retrieval-Augmented Generation (RAG)** to answer your questions based *only* on the uploaded **APIs Decoded** presentation slides.")

# Sidebar layout
with st.sidebar:
    st.header("📄 Knowledge Source Chunks")
    st.markdown(f"Loaded **{len(chunks)} slide chunks** from the presentation. Here is the context available in the database:")
    
    # Display slides in an expander
    for idx, chunk in enumerate(chunks):
        title = f"Slide {idx + 1}: "
        # Extract title from text if present
        first_lines = chunk.split("\n")
        for line in first_lines:
            if "Title:" in line or "Slide" in line:
                title += line.replace("Title:", "").replace("Slide", "").replace("##", "").replace("-", "").strip()
                break
        with st.expander(title):
            st.markdown(chunk)

# Session state for chat history
if "messages" not in st.session_state:
    st.session_state.messages = []
if "last_retrieved" not in st.session_state:
    st.session_state.last_retrieved = []

# Main Layout: Two columns - Left for Chat, Right for Retrieval Inspector
col_chat, col_inspect = st.columns([2, 1])

with col_inspect:
    st.header("🔍 RAG Retriever Inspector")
    st.caption("This shows the exact document chunks matched by vector similarity for your last question.")
    
    if st.session_state.last_retrieved:
        for score, text, slide_num in st.session_state.last_retrieved:
            st.markdown(f"""
            <div class="retrieved-card">
                <span class="score-badge">Similarity: {score:.4f}</span>
                <h4>Slide {slide_num}</h4>
                <p>{text[:250]}...</p>
            </div>
            """, unsafe_allow_html=True)
    else:
        st.info("Ask a question in the chat to see the retrieved slides here.")

with col_chat:
    # Display previous messages
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])
            
    # Input box
    if user_query := st.chat_input("Ask a question (e.g., 'What are the 4 core REST methods?', 'Why do we need APIs?')"):
        # Add user message
        st.session_state.messages.append({"role": "user", "content": user_query})
        with st.chat_message("user"):
            st.write(user_query)
            
        # Retrieve context
        with st.spinner("Retrieving slides..."):
            retrieved = search_vector_store(user_query, chunks, chunk_embeddings, top_k=2)
            st.session_state.last_retrieved = retrieved
            
        # Generate Answer
        with st.spinner("Generating answer..."):
            answer = generate_llm_response(user_query, retrieved)
            
        # Add assistant response
        st.session_state.messages.append({"role": "assistant", "content": answer})
        with st.chat_message("assistant"):
            st.write(answer)
            
        # Rerun to refresh the inspector column
        st.rerun()
