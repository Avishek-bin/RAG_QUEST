# RAG_QUEST



## Project Folder Structure

RAG_QUEST/
│
├── app/
│   ├── main.py
│   │
│   ├── core/
│   │   ├── config.py
│   │   └── constants.py
│   │
│   ├── ingestion/
│   │   ├── document_loader.py
│   │   ├── email_loader.py
│   │   ├── slack_loader.py
│   │   ├── log_loader.py
│   │   ├── database_loader.py
│   │   └── ingestion_pipeline.py
│   │
│   ├── preprocessing/
│   │   ├── text_cleaner.py
│   │   ├── chunker.py
│   │   └── metadata_extractor.py
│   │
│   ├── embeddings/
│   │   └── embedding_model.py
│   │
│   ├── vectorstore/
│   │   ├── pinecone_client.py
│   │   └── vector_store.py
│   │
│   ├── retrieval/
│   │   ├── vector_retriever.py
│   │   ├── keyword_retriever.py
│   │   ├── sql_retriever.py
│   │   └── hybrid_retriever.py
│   │
│   ├── database/
│   │   └── sqlite_client.py
│   │
│   ├── services/
│   │   ├── llm_service.py
│   │   ├── rag_service.py
│   │   ├── investigation_service.py
│   │   └── citation_service.py
│   │
│   ├── prompts/
│   │   ├── rag_prompt.py
│   │   └── investigation_prompt.py
│   │
│   ├── routes/
│   │   ├── query.py
│   │   └── ingestion.py
│   │
│   └── schemas/
│       ├── request.py
│       └── response.py
│
├── dataset/
│   ├── database/
│   │   └── mwi_enterprise.db
│   │
│   ├── documents/
│   │   ├── policies/
│   │   ├── architecture/
│   │   ├── incident_reports/
│   │   ├── financial/
│   │   ├── agreements/
│   │   └── other/
│   │
│   ├── emails/
│   │   ├── emails.json
│   │   └── attachments/
│   │       ├── dmca_notice_apex_audio_vortex.txt
│   │       └── hdfc_fraud_alert_nov17.txt
│   │
│   ├── slack/
│   │   ├── channels.json
│   │   ├── messages.json
│   │   └── users.json
│   │
│   └── logs/
│       ├── auth_access.log
│       ├── cloud_acl_audit.json
│       ├── gifting_events.csv
│       ├── moderation_audit.log
│       ├── payment_gateway.csv
│       └── rtmp_ingest.log
│
├── scripts/
│   ├── ingest_documents.py
│   ├── ingest_emails.py
│   ├── ingest_slack.py
│   ├── ingest_logs.py
│   └── ingest_all.py
│
├── tests/
│   ├── test_ingestion.py
│   ├── test_retrieval.py
│   └── test_citations.py
│
├── .env
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
