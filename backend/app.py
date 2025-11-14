import os
import uuid
from flask import Flask, request, jsonify
from flask_cors import CORS
import pdfplumber
from PIL import Image
import pytesseract
from dotenv import load_dotenv
import time
import logging

# Add docx support
try:
    from docx import Document
    DOCX_AVAILABLE = True
    logging.info("Successfully imported python-docx")
except ImportError:
    DOCX_AVAILABLE = False
    logging.warning("python-docx not installed. DOCX support disabled.")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Gemini SDK
try:
    import google.generativeai as genai
    from google.generativeai.types import GenerationConfig
    logger.info("Successfully imported Google Generative AI SDK")
except ImportError as e:
    logger.error(f"Failed to import Google Generative AI SDK: {e}")
    genai = None
    GenerationConfig = None

load_dotenv()

app = Flask(__name__)
CORS(app)

UPLOAD_FOLDER = "./uploads"
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "docx"}  # Added docx
MAX_CONTENT_LENGTH = 16 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

# Gemini Config
GEMINI_MODEL_NAME = os.environ.get("GEMINI_MODEL", "gemini-1.5-flash")
GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")

if not GOOGLE_API_KEY:
    logger.error("⚠️ GOOGLE_API_KEY is not set in environment variables!")

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# Helpers
def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def extract_text_from_pdf(path):
    text = ""
    try:
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                txt = page.extract_text()
                if txt:
                    text += txt + "\n"
        logger.info(f"Extracted {len(text)} characters from PDF")
    except Exception as e:
        logger.error(f"PDF extraction failed: {e}")
        return ""
    return text.strip()

def extract_text_from_image(path):
    try:
        image = Image.open(path)
        text = pytesseract.image_to_string(image).strip()
        logger.info(f"Extracted {len(text)} characters from image")
        return text
    except Exception as e:
        logger.error(f"Image OCR failed: {e}")
        return ""

def extract_text_from_docx(path):
    """Extract text from a .docx file"""
    if not DOCX_AVAILABLE:
        logger.error("python-docx not available. Install: pip install python-docx")
        return ""
    
    try:
        doc = Document(path)
        paragraphs = []
        for paragraph in doc.paragraphs:
            if paragraph.text.strip():
                paragraphs.append(paragraph.text)
        
        # Also extract from tables if any
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    if cell.text.strip():
                        paragraphs.append(cell.text)
        
        text = '\n'.join(paragraphs)
        logger.info(f"Extracted {len(text)} characters from DOCX")
        return text.strip()
    except Exception as e:
        logger.error(f"DOCX extraction failed: {e}")
        return ""


def split_text_into_chunks(text, max_chunk_size=10000):
    """
    Split large text into smaller chunks to avoid Gemini API limits
    """
    chunks = []
    current_chunk = ""
    
    sentences = text.split('. ')
    
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
            
        if len(current_chunk) + len(sentence) < max_chunk_size:
            current_chunk += sentence + '. '
        else:
            if current_chunk.strip():
                chunks.append(current_chunk.strip())
            current_chunk = sentence + '. '
    
    if current_chunk.strip():
        chunks.append(current_chunk.strip())
    
    logger.info(f"Split text into {len(chunks)} chunks")
    return chunks


def summarize_chunks_individually(chunks, summary_length="long"):
    """
    Summarize each chunk individually using Gemini
    """
    chunk_summaries = []
    
    for i, chunk in enumerate(chunks):
        logger.info(f"Summarizing chunk {i+1}/{len(chunks)} (length: {len(chunk)} chars)")
        
        # Create prompt for this chunk
        prompt = (
            f"You are an expert summarization assistant. Provide a '{summary_length}' summary "
            f"of the following text chunk. The summary should be clear, concise, and "
            f"highlight the key points and main ideas. Output only the summary.\n\n"
            f"TEXT CHUNK:\n{chunk}"
        )
        
        try:
            # Configure Gemini
            genai.configure(api_key=GOOGLE_API_KEY)
            
            # Define token limits
            length_map = {
                "short": 150,
                "medium": 300,
                "long": 500
            }
            max_tokens = length_map.get(summary_length, 500)
            
            generation_config = GenerationConfig(
                temperature=0.2,
                top_p=0.95,
                top_k=64,
                max_output_tokens=max_tokens
            )
            
            model = genai.GenerativeModel(
                model_name=GEMINI_MODEL_NAME,
                generation_config=generation_config
            )
            
            # Generate summary for this chunk
            response = model.generate_content(prompt)
            
            if response.candidates and response.candidates[0].content.parts:
                chunk_summary = response.candidates[0].content.parts[0].text.strip()
                chunk_summaries.append(chunk_summary)
                logger.info(f"Successfully summarized chunk {i+1}")
            else:
                logger.warning(f"Failed to summarize chunk {i+1}, finish_reason: {response.candidates[0].finish_reason if response.candidates else 'None'}")
                chunk_summaries.append(f"Chunk {i+1} summary failed")
                
        except Exception as e:
            logger.error(f"Error summarizing chunk {i+1}: {e}")
            chunk_summaries.append(f"Chunk {i+1} summary failed due to error")
    
    return chunk_summaries


def combine_summaries(chunk_summaries, summary_length="long"):
    """
    Combine individual chunk summaries into a final summary
    """
    if len(chunk_summaries) == 1:
        return chunk_summaries[0]
    
    combined_text = "\n\n".join([f"Section {i+1}: {summary}" for i, summary in enumerate(chunk_summaries)])
    
    prompt = (
        f"You are an expert summarization assistant. Combine the following section summaries "
        f"into a single cohesive '{summary_length}' summary. Maintain the key points from each "
        f"section while creating a unified narrative. Output only the final summary.\n\n"
        f"SECTION SUMMARIES:\n{combined_text}"
    )
    
    try:
        # Configure Gemini
        genai.configure(api_key=GOOGLE_API_KEY)
        
        # Define token limits for final summary
        length_map = {
            "short": 200,
            "medium": 400,
            "long": 600
        }
        max_tokens = length_map.get(summary_length, 600)
        
        generation_config = GenerationConfig(
            temperature=0.2,
            top_p=0.95,
            top_k=64,
            max_output_tokens=max_tokens
        )
        
        model = genai.GenerativeModel(
            model_name=GEMINI_MODEL_NAME,
            generation_config=generation_config
        )
        
        # Generate final combined summary
        response = model.generate_content(prompt)
        
        if response.candidates and response.candidates[0].content.parts:
            final_summary = response.candidates[0].content.parts[0].text.strip()
            logger.info("Successfully combined chunk summaries into final summary")
            return final_summary
        else:
            logger.warning(f"Failed to combine summaries, finish_reason: {response.candidates[0].finish_reason if response.candidates else 'None'}")
            # Fallback: just join the summaries
            return "\n\n".join(chunk_summaries)
            
    except Exception as e:
        logger.error(f"Error combining summaries: {e}")
        # Fallback: just join the summaries
        return "\n\n".join(chunk_summaries)


def call_gemini_summarizer(text, summary_length="long"):
    if not genai:
        error_msg = "Gemini SDK missing. Install: pip install google-generativeai"
        logger.error(error_msg)
        return error_msg

    if not GOOGLE_API_KEY:
        error_msg = "Missing GOOGLE_API_KEY"
        logger.error(error_msg)
        return error_msg
    
    try:
        genai.configure(api_key=GOOGLE_API_KEY)
        logger.info("Configured Gemini API key")
    except Exception as e:
        error_msg = f"Failed to configure Gemini API: {e}"
        logger.error(error_msg)
        return error_msg

    # Check if text is too long and needs chunking
    if len(text) > 12000:  # If text is longer than 12k chars, use chunking
        logger.info(f"Text is too long ({len(text)} chars), using chunking method")
        
        # Split text into chunks
        chunks = split_text_into_chunks(text, max_chunk_size=10000)
        
        if len(chunks) == 0:
            return "No meaningful text found to summarize."
        
        # Summarize each chunk
        chunk_summaries = summarize_chunks_individually(chunks, summary_length)
        
        # Combine chunk summaries
        final_summary = combine_summaries(chunk_summaries, summary_length)
        
        return final_summary
    
    else:
        # For shorter texts, use the original method
        logger.info(f"Text is short enough ({len(text)} chars), using direct method")
        
        # Enhanced prompt for direct summarization
        prompt = (
            f"You are an expert summarization assistant. Your task is to generate a concise, clear, and accurate summary "
            f"of the following text. Focus on the main ideas, key points, and important details. Do NOT include any "
            f"introduction, conclusion, or meta-commentary. Output ONLY the summary text.\n\n"
            f"SUMMARY LENGTH: {summary_length}\n"
            f"TEXT:\n{text}"
        )

        # Define token limits for each length
        length_map = {
            "short": 150,
            "medium": 300,
            "long": 500
        }
        max_tokens = length_map.get(summary_length, 500)

        if not GenerationConfig:
            error_msg = "Failed to import Gemini GenerationConfig"
            logger.error(error_msg)
            return error_msg

        try:
            generation_config = GenerationConfig(
                temperature=0.2,
                top_p=0.95,
                top_k=64,
                max_output_tokens=max_tokens
            )
            model = genai.GenerativeModel(
                model_name=GEMINI_MODEL_NAME,
                generation_config=generation_config
            )
            logger.info(f"Initialized Gemini model: {GEMINI_MODEL_NAME}")
        except Exception as e:
            error_msg = f"Error initializing Gemini Model: {e}"
            logger.error(error_msg)
            return error_msg

        MAX_RETRIES = 3
        for attempt in range(MAX_RETRIES):
            try:
                logger.info(f"Calling Gemini API (attempt {attempt + 1})")
                response = model.generate_content(prompt)

                if not response.candidates:
                    error_msg = "Gemini API Error: No candidates returned."
                    logger.warning(error_msg)
                    return error_msg

                candidate = response.candidates[0]
                finish_reason = candidate.finish_reason
                logger.info(f"Gemini finish reason: {finish_reason}")

                if not hasattr(candidate, 'content') or not candidate.content.parts:
                    error_msg = f"Gemini API Error: No content parts. finish_reason={finish_reason}"
                    logger.warning(error_msg)
                    return error_msg

                summary_text = candidate.content.parts[0].text.strip()
                logger.info(f"Successfully received summary from Gemini (length: {len(summary_text)} chars)")
                return summary_text

            except Exception as e:
                error_message = str(e)
                logger.error(f"Gemini API Error (Attempt {attempt+1}): {error_message}")
                if attempt < MAX_RETRIES - 1:
                    sleep_time = 2 ** attempt
                    logger.info(f"Retrying in {sleep_time} seconds...")
                    time.sleep(sleep_time)
                    continue
                else:
                    return f"Gemini API Error: {error_message}"
        
        return "Gemini API failed after all retries."


# --- Main route ---
@app.route("/summarize", methods=["POST"])
def summarize_file():
    try:
        logger.info("Received POST request to /summarize")
        
        if "file" not in request.files:
            error_msg = "No file uploaded"
            logger.error(error_msg)
            return jsonify({"error": error_msg}), 400

        file = request.files["file"]
        summary_length = request.form.get("length", "long")

        if file.filename == "":
            error_msg = "No file selected"
            logger.error(error_msg)
            return jsonify({"error": error_msg}), 400

        if not allowed_file(file.filename):
            error_msg = "Invalid file type. Allowed types: PDF, PNG, JPG, JPEG, DOCX"
            logger.error(error_msg)
            return jsonify({"error": error_msg}), 400

        filename = str(uuid.uuid4()) + os.path.splitext(file.filename)[1]
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        file.save(filepath)
        logger.info(f"Saved file: {filepath}")

        try:
            ext = filename.rsplit(".", 1)[1].lower()
            logger.info(f"Processing file extension: {ext}")
            
            # Handle different file types
            if ext == "pdf":
                text = extract_text_from_pdf(filepath)
            elif ext in ["png", "jpg", "jpeg"]:
                text = extract_text_from_image(filepath)
            elif ext == "docx":
                text = extract_text_from_docx(filepath)
            else:
                error_msg = f"Unsupported file extension: {ext}"
                logger.error(error_msg)
                return jsonify({"error": error_msg}), 400

            if not text.strip():
                error_msg = "Could not extract meaningful text from file. Please ensure the document contains readable text."
                logger.error(error_msg)
                return jsonify({"error": error_msg}), 400

            logger.info(f"Extracted text length: {len(text)} characters")
            
            summary = call_gemini_summarizer(text, summary_length)
            
            if summary.startswith("Gemini API Error:"):
                logger.error(f"Summary generation failed: {summary}")
                return jsonify({"error": summary}), 503
            
            if summary.startswith("Gemini SDK missing") or summary.startswith("Missing GOOGLE_API_KEY"):
                logger.error(f"Configuration error: {summary}")
                return jsonify({"error": summary}), 500

            logger.info("Successfully generated summary")
            return jsonify({"summary": summary})

        finally:
            try:
                os.remove(filepath)
                logger.info(f"Cleaned up temporary file: {filepath}")
            except Exception as e:
                logger.warning(f"Failed to remove temporary file {filepath}: {e}")

    except Exception as e:
        error_msg = f"Internal Server Error: {str(e)}"
        logger.error(error_msg, exc_info=True)  # This will print the full traceback
        return jsonify({"error": error_msg}), 500


if __name__ == "__main__":
    # app.run(debug=True, host="127.0.0.1", port=5000)
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)