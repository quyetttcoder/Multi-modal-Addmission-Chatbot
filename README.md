# Multi-Modal University Admission RAG Chatbot

An advanced, production-grade multi-modal Retrieval-Augmented Generation (RAG) chatbot designed for university admissions consultation. The system supports multi-modal interactions, allowing prospective students to query via text, upload academic records (transcript images), use voice input, and receive both text and synthetic speech responses. For speech recognition, the system integrates Vietnote-ASR, an external Automatic Speech Recognition (ASR) solution for converting Vietnamese speech into text. A dedicated stt_server.py module in the backend directory establishes a WebSocket connection to facilitate real-time audio streaming and speech-to-text communication between the client and the ASR service.

## Architecture & Workflow

The core conversational engine is orchestrated using **LangGraph** and **LangChain**, implementing a sophisticated graph-based state machine that dynamically determines when to query external knowledge bases, grade retrieval relevance, and rewrite queries if necessary.

```
                  +---------------------------+
                  | generate_query_or_respond |
                  +---------------------------+
                    /                       \
          (Tool Call)                       (No Tool Call)
                   v                           v
             +----------+                     END
             | retrieve |
             +----------+
                   |
                   v
           +----------------+
           | grade_documents|
           +----------------+
              /          \
     (Relevant)            (Not Relevant)
          v                      v
 +------------------+   +-------------------+
 | generate_answer  |   | generate_new_query|
 +------------------+   +-------------------+
          |                      |
         END                     v
                         +------------------+
                         | retrieve_new_docs|
                         +------------------+
                                  |
                                  v
                         +----------------+
                         | grade_documents|
                         +----------------+
                            /          \
                   (Relevant)            (Retry limit reached /
                        v                  not relevant)
               +------------------+              v
               | generate_answer  |             END
               +------------------+
                        |
                       END
```

### Graph Execution Nodes & Conditional Routing
1. **`generate_query_or_respond`**:Acts as the entry point and decides whether the user's question requires knowledge-base retrieval. If a tool call is requested, the graph proceeds to **`retrieve`**; otherwise, the graph ends with the direct response.
2. **`retrieve` (Tool Node)**: Executes hybrid searches against the vector database when tool calls are triggered.
3. **`grade_documents`**: Assesses the relevance of retrieved documents to filter out noise. If documents are insufficient, routes to query rewriting.
4. **`generate_new_query`**: Rewrites and optimizes the retrieval query for subsequent search passes.
5. **`retrieve_new_docs`**: Searches Qdrant with the rewritten query, retrieves up to 10 documents, and stores the resulting context in the graph state before relevance grading.
6. **`generate_answer`**: Synthesizes the final response for the user based on verified context.

## Performance Benchmarks

- **Standard Response (No Retrieval)**: ~2 - 4 seconds.
- **Complex Multi-Step Retrieval (With Query Rewriting & Document Grading)**: ~4 - 8 seconds.

## Project Structure

```text
├── backend/
│   ├── agent/
│   │   ├── nodes/
│   │   │   ├── gen_query_or_response.py
│   │   │   ├── gen_answer.py
│   │   │   ├── grade_docs.py
│   │   │   ├── gen_new_query.py
│   │   │   └── tool_node.py
│   │   ├── agent.py
│   │   ├── helper.py
│   │   ├── prompts.py
│   │   └── state.py
│   ├── all_models/
│   │   ├── chat_llm.py
│   │   ├── openrouter_llm.py
│   │   └── vector_db.py
│   ├── service/
│   │   └── agent.py
│   ├── vector_database/
│   │   ├── create_add_documents.py
│   │   ├── create_db.py
│   │   └── documents_metadata.py
│   ├── main.py
│   ├── voice_reduce_api.py
│   ├── stt_server.py
│   └── voice.py
├── frontend/
│     ├── app/
│     │   ├── components/
│     │   │   ├── Conversation.tsx
│     │   │   ├── Dialog.tsx
│     │   │   ├── PreviewImage.tsx
│     │   │   └── VoiceRecognite.tsx
│     │   ├── globals.css
│     │   ├── layout.tsx
│     │   └── page.tsx
│     ├── public/
│     │   ├── pcm_processor.js
│     ├── package.json
│     ├── next.config.ts
│     ├── postcss.config.mjs
│     └── tsconfig.json
├── .gitignore
└── README.md
```

## Getting Started

### Prerequisites

- Python 3.10+
- Node.js 18+
- Qdrant instance
- API Keys: OpenRouter API Key, ElevenLabs API Key

### Backend Setup

1. Clone the repository and navigate to the backend directory:
   ```bash
   cd backend
   ```
2. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate
   ```
3. Configure environment variables in a `.env` file:
   ```env
   OPENROUTER_API_KEY=your_openrouter_api_key
   ELEVENLABS_API_KEY=your_elevenlabs_api_key
   QDRANT_URL=your_qdrant_url
   QDRANT_API_KEY=your_qdrant_api_key
   ```
4. Run the FastAPI server:
   ```bash
   python -m chatbot_backend.main
   ```
5. Run Vietnote-ASR server (Optional):

   First, clone repo in this link https://github.com/kaisye/vietnote-asr and follow the instruction:
   ```bash
   git clone https://github.com/kaisye/vietnote-asr && cd vietnote-asr
   pip install -e ".[asr]"
   ```
   
   If you encounter issues downloading files when running the command:
   ```bash
   bash scripts/download_models.sh streaming/int8
   ```
   
   Try this url path https://huggingface.co/Kaisye/VietNote-Zipformer-78M-Streaming/tree/main/streaming/fp32, download all files and
   create a folder named "models/streaming/fp32".
   Download "token.txt" and "bpe.model" at https://huggingface.co/Kaisye/VietNote-Zipformer-78M-Streaming/blob/main and place it in folder "models".
   Another file to download is silero_vad.onnx at https://github.com/snakers4/silero-vad/blob/master/src/silero_vad/data/silero_vad.onnx, placed in folder "models".
   
   Use this command to run STT server:
   ```bash
   uvicorn stt_server:app --host 127.0.0.1 --port 8000
   ```

   If want to use Openrouter API, change import from "voice_reduce_api" to "voice" at file "backend/main.py".

### Frontend Setup

1. Navigate to the frontend directory:
   ```bash
   cd .\fronted\
   ```
2. Install dependencies:
   ```bash
   npm install
   ```
3. Run the development server:
   ```bash
   npm run dev
