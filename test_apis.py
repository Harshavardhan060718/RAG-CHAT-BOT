import os
from dotenv import load_dotenv
from pinecone import Pinecone
from groq import Groq

# Load environment
load_dotenv()

print("Testing Pinecone Inference...")
pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))
res = pc.inference.embed(
    model="llama-text-embed-v2",
    inputs=["Hello world"],
    parameters={"input_type": "query"}
)
print("Pinecone Embedding generated successfully! Dimension:", len(res.data[0].values))

print("\nTesting Groq API...")
groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))
chat_completion = groq_client.chat.completions.create(
    messages=[
        {"role": "user", "content": "Say hello!"}
    ],
    model="llama-3.3-70b-versatile",
)
print("Groq Response:", chat_completion.choices[0].message.content)
