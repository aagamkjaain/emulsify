import os
import tempfile

from dotenv import load_dotenv
import google.generativeai as genai
from pypdf import PdfReader
import streamlit as st
import weaviate

try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
except ImportError:
    from langchain.text_splitter import RecursiveCharacterTextSplitter

load_dotenv()

COLLECTION_NAME = "Document"


@st.cache_resource
def get_gemini_model():
    """Initialize and cache the Gemini model if GOOGLE_API_KEY is configured."""
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key or api_key == "your_google_api_key_here":
        return None
    genai.configure(api_key=api_key)
    model_name = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip()
    return genai.GenerativeModel(model_name)


@st.cache_resource
def get_weaviate_client():
    """Connect to Weaviate and ensure the Document collection exists."""
    host = os.getenv("WEAVIATE_HOST", "localhost")
    port = int(os.getenv("WEAVIATE_PORT", "8080"))
    grpc_port = int(os.getenv("WEAVIATE_GRPC_PORT", "50051"))

    try:
        client = weaviate.connect_to_local(
            host=host,
            port=port,
            grpc_port=grpc_port,
            skip_init_checks=True,
        )
        if not client.collections.exists(COLLECTION_NAME):
            client.collections.create(
                name=COLLECTION_NAME,
                vectorizer_config=weaviate.classes.config.Configure.Vectorizer.text2vec_transformers(),
                properties=[
                    weaviate.classes.config.Property(name="content", data_type=weaviate.classes.config.DataType.TEXT),
                    weaviate.classes.config.Property(name="category", data_type=weaviate.classes.config.DataType.TEXT),
                    weaviate.classes.config.Property(name="source", data_type=weaviate.classes.config.DataType.TEXT),
                ],
            )
        return client
    except Exception as exc:
        st.error(f"Weaviate connection failed: {exc}")
        return None


def process_pdf(file) -> str:
    """Extract text from an uploaded Streamlit PDF file."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as temp_file:
        temp_file.write(file.getvalue())
        temp_path = temp_file.name

    try:
        pdf = PdfReader(temp_path)
        pages = [page.extract_text() or "" for page in pdf.pages]
        return " ".join(p.strip() for p in pages if p.strip())
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


def chunk_text(text: str):
    """Split extracted text into overlapping chunks."""
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        length_function=len,
    )
    return [c.strip() for c in text_splitter.split_text(text) if c.strip()]


def categorize_chunks_batch(chunks, model):
    """Categorize multiple chunks in a single Gemini request."""
    if not chunks:
        return []
    if not model:
        return ["document"] * len(chunks)

    prompt = (
        "Categorize each of the following text chunks into a single word category. "
        "Return only the categories, one per line, in the same order as the chunks:\n\n"
    )
    for i, chunk in enumerate(chunks, 1):
        prompt += f"Chunk {i}:\n{chunk[:500]}...\n\n"
    prompt += "Categories (one per line):"

    try:
        response = model.generate_content(prompt)
        categories = [cat.strip() for cat in (response.text or "").strip().split("\n") if cat.strip()]
        if len(categories) != len(chunks):
            return ["document"] * len(chunks)
        return categories
    except Exception:
        return ["document"] * len(chunks)


def store_in_weaviate(chunks, source_name: str, client, model):
    """Store categorized chunks in Weaviate using dynamic batching."""
    categories = categorize_chunks_batch(chunks, model)
    document_collection = client.collections.get(COLLECTION_NAME)
    with document_collection.batch.dynamic() as batch:
        for chunk, category in zip(chunks, categories):
            batch.add_object(
                properties={
                    "content": chunk,
                    "category": category,
                    "source": source_name,
                }
            )


def search_weaviate(query: str, client, model):
    """Enhance query with Gemini (if available) and search Weaviate."""
    search_text = query.strip()
    if model and search_text:
        try:
            prompt = (
                "Rewrite this search query into concise keywords for semantic document search. "
                f"Return only the rewritten query, nothing else: {search_text}"
            )
            enhanced = (model.generate_content(prompt).text or "").strip()
            if enhanced:
                search_text = enhanced
        except Exception:
            pass

    document_collection = client.collections.get(COLLECTION_NAME)
    try:
        response = document_collection.query.hybrid(
            query=search_text,
            alpha=0.5,
            limit=5,
        )
        return response.objects
    except Exception:
        response = document_collection.query.bm25(
            query=search_text,
            query_properties=["content", "category"],
            limit=5,
        )
        return response.objects


# Streamlit UI
st.title("PDF Document Search Engine")

client = get_weaviate_client()
model = get_gemini_model()

if not model:
    st.warning("GOOGLE_API_KEY is not configured. Categorization and query enhancement will use defaults.")

uploaded_file = st.file_uploader("Choose a PDF file", type="pdf")
if uploaded_file is not None and st.button("Process PDF"):
    if not client:
        st.error("Cannot process PDF: Weaviate is not connected.")
    else:
        with st.spinner("Processing PDF..."):
            text = process_pdf(uploaded_file)
            if not text:
                st.error("No extractable text found in this PDF.")
            else:
                chunks = chunk_text(text)
                store_in_weaviate(chunks, uploaded_file.name, client, model)
                st.success(f"Processed {len(chunks)} chunks from {uploaded_file.name}!")

search_query = st.text_input("Enter your search query")
if search_query and st.button("Search"):
    if not client:
        st.error("Cannot search: Weaviate is not connected.")
    else:
        with st.spinner("Searching..."):
            results = search_weaviate(search_query, client, model)
            if not results:
                st.info("No matching results found.")
            for result in results:
                st.write("---")
                st.write("**Source:**", result.properties.get("source", "Unknown"))
                st.write("**Category:**", result.properties.get("category", "Unknown"))
                st.write("**Content:**", result.properties.get("content", "No content"))
