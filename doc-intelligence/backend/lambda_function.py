import os
import uuid
import boto3
from fastapi import FastAPI, UploadFile, File, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum
from datetime import datetime
from dotenv import load_dotenv
from boto3.dynamodb.conditions import Key
from groq import Groq

from pdf_extractor import extract_text_from_pdf

load_dotenv()

# =========================
# ENV
# =========================
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
S3_BUCKET_NAME = os.environ.get("S3_BUCKET_NAME")
DOCUMENTS_TABLE = os.environ.get("DYNAMODB_TABLE", "Documents")

# ⚠️ your new table name
QUERIES_TABLE_NAME = "Queriess"

GROQ_API_KEY = os.environ.get("GROQ_API_KEY")

# =========================
# AWS CLIENTS
# =========================
s3 = boto3.client("s3", region_name=AWS_REGION)

dynamodb = boto3.resource("dynamodb", region_name=AWS_REGION)
documents_table = dynamodb.Table(DOCUMENTS_TABLE)
queries_table = dynamodb.Table(QUERIES_TABLE_NAME)

# =========================
# APP
# =========================
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================
# GROQ
# =========================
def call_groq(document_text: str, question: str):
    client = Groq(api_key=GROQ_API_KEY)

    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[
            {
                "role": "system",
                "content": "Answer ONLY from the document. If not found, say 'Not found in document'."
            },
            {
                "role": "user",
                "content": f"Document:\n{document_text}\n\nQuestion:\n{question}"
            }
        ]
    )

    return response.choices[0].message.content


# =========================
# ROOT
# =========================
@app.get("/")
def root():
    return {"status": "DocAI running on AWS"}

# =========================
# UPLOAD DOCUMENT
# =========================
@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    try:
        file_bytes = await file.read()
        text = extract_text_from_pdf(file_bytes)

        if text.startswith("Error"):
            raise HTTPException(status_code=400, detail=text)

        document_id = str(uuid.uuid4())
        now = datetime.utcnow().isoformat()

        s3_key = f"documents/{document_id}/{file.filename}"

        # Upload to S3
        s3.put_object(
            Bucket=S3_BUCKET_NAME,
            Key=s3_key,
            Body=file_bytes
        )

        # Save in Documents table
        documents_table.put_item(
            Item={
                "documentID": document_id,
                "fileName": file.filename,
                "uploadedAt": now,
                "textLength": len(text),
                "s3Key": s3_key,
                "extractedText": text
            }
        )

        return {
            "documentId": document_id,
            "fileName": file.filename,
            "message": "Uploaded successfully"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =========================
# LIST DOCUMENTS (AWS TABLE POWER)
# =========================
@app.get("/documents")
def get_documents():
    try:
        res = documents_table.scan()
        items = res.get("Items", [])

        items.sort(key=lambda x: x.get("uploadedAt", ""), reverse=True)
        return items

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =========================
# ASK QUESTION (FIXED WITH QUERIESS TABLE)
# =========================
@app.post("/ask")
async def ask_question(request: Request):
    try:
        data = await request.json()
        document_id = data.get("documentId")
        question = data.get("question")

        if not document_id or not question:
            raise HTTPException(status_code=400, detail="Missing data")

        # fetch document
        doc = documents_table.get_item(
            Key={"documentID": document_id}
        ).get("Item")

        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")

        document_text = doc.get("extractedText")

        if not document_text:
            pdf_obj = s3.get_object(
                Bucket=S3_BUCKET_NAME,
                Key=doc["s3Key"]
            )
            document_text = extract_text_from_pdf(pdf_obj["Body"].read())

        # AI response
        answer = call_groq(document_text, question)

        # =========================
        # SAVE TO QUERIESS TABLE (IMPORTANT FIX)
        # =========================
        queries_table.put_item(
            Item={
                "documentID": document_id,      # PK
                "askedAt": datetime.utcnow().isoformat(),  # SK
                "queryID": str(uuid.uuid4()),
                "question": question,
                "answer": answer
            }
        )

        return {
            "answer": answer
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =========================
# QUERY HISTORY (FAST - NO SCAN)
# =========================
@app.get("/history/{documentId}")
def history(documentId: str):
    try:
        res = queries_table.query(
            KeyConditionExpression=Key("documentID").eq(documentId)
        )

        items = res.get("Items", [])
        items.sort(key=lambda x: x.get("askedAt", ""), reverse=True)

        return items

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =========================
# LAMBDA HANDLER
# =========================
handler = Mangum(app)

# import os
# import uuid
# import boto3
# from fastapi import FastAPI, UploadFile, File, HTTPException, Request
# from fastapi.middleware.cors import CORSMiddleware
# from mangum import Mangum
# from datetime import datetime
# from dotenv import load_dotenv
# from boto3.dynamodb.conditions import Key
# from groq import Groq

# from pdf_extractor import extract_text_from_pdf

# load_dotenv()

# # =========================
# # ENV VARIABLES
# # =========================
# AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
# S3_BUCKET_NAME = os.environ.get("S3_BUCKET_NAME")
# DYNAMODB_TABLE = os.environ.get("DYNAMODB_TABLE", "Documents")
# GROQ_API_KEY = os.environ.get("GROQ_API_KEY")

# # =========================
# # AWS CLIENTS
# # =========================
# s3 = boto3.client("s3", region_name=AWS_REGION)

# dynamodb = boto3.resource("dynamodb", region_name=AWS_REGION)
# documents_table = dynamodb.Table(DYNAMODB_TABLE)
# queries_table = dynamodb.Table("Queries")

# # =========================
# # FASTAPI APP
# # =========================
# app = FastAPI()

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["*"],
#     allow_credentials=True,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# # =========================
# # GROQ FUNCTION (FIXED)
# # =========================
# def call_groq(document_text: str, question: str):
#     client = Groq(api_key=GROQ_API_KEY)

#     response = client.chat.completions.create(
#         model="llama-3.1-8b-instant",
#         messages=[
#             {
#                 "role": "system",
#                 "content": "You are an expert document assistant. Answer strictly based on the provided document."
#             },
#             {
#                 "role": "user",
#                 "content": f"""
# Document:
# {document_text}

# Question:
# {question}
# """
#             }
#         ]
#     )

#     return response.choices[0].message.content


# # =========================
# # ROOT
# # =========================
# @app.get("/")
# async def root():
#     return {"status": "Backend running successfully"}

# # =========================
# # UPLOAD PDF
# # =========================
# @app.post("/upload")
# async def upload_file(file: UploadFile = File(...)):
#     try:
#         print("STEP 1: Reading file")
#         file_bytes = await file.read()

#         print("STEP 2: Extracting PDF text")
#         text = extract_text_from_pdf(file_bytes)

#         if text.startswith("Error"):
#             raise HTTPException(status_code=400, detail=text)

#         document_id = str(uuid.uuid4())
#         now = datetime.utcnow().isoformat()

#         print("STEP 3: Uploading to S3")
#         s3_key = f"documents/{document_id}/{file.filename}"

#         s3.put_object(
#             Bucket=S3_BUCKET_NAME,
#             Key=s3_key,
#             Body=file_bytes
#         )

#         print("STEP 4: Saving to DynamoDB")
#         documents_table.put_item(
#             Item={
#                 "documentID": document_id,
#                 "fileName": file.filename,
#                 "uploadedAt": now,
#                 "textLength": len(text),
#                 "s3Key": s3_key
#             }
#         )

#         return {
#             "documentId": document_id,
#             "fileName": file.filename,
#             "message": "Upload successful"
#         }

#     except Exception as e:
#         print("UPLOAD ERROR:", str(e))
#         raise HTTPException(status_code=500, detail=str(e))


# # =========================
# # ASK QUESTION
# # =========================
# @app.post("/ask")
# async def ask_question(request: Request):
#     try:
#         print("STEP A: Reading request")

#         data = await request.json()
#         document_id = data.get("documentId")
#         question = data.get("question")

#         if not document_id or not question:
#             raise HTTPException(status_code=400, detail="Missing documentId or question")

#         print("STEP B: Fetching document")
#         doc_response = documents_table.get_item(
#             Key={"documentID": document_id}
#         )

#         doc_item = doc_response.get("Item")

#         if not doc_item:
#             raise HTTPException(status_code=404, detail="Document not found")

#         print("STEP C: Downloading from S3")
#         s3_key = doc_item["s3Key"]

#         pdf_obj = s3.get_object(
#             Bucket=S3_BUCKET_NAME,
#             Key=s3_key
#         )

#         pdf_bytes = pdf_obj["Body"].read()

#         print("STEP D: Extracting text")
#         document_text = extract_text_from_pdf(pdf_bytes)

#         if document_text.startswith("Error"):
#             raise HTTPException(status_code=400, detail=document_text)

#         print("STEP E: Calling Groq")
#         answer = call_groq(document_text, question)

#         print("STEP F: Saving Q&A")

#         query_id = str(uuid.uuid4())
#         asked_at = datetime.utcnow().isoformat()

#         queries_table.put_item(
#             Item={
#                 "queryID": query_id,
#                 "documentID": document_id,
#                 "question": question,
#                 "answer": answer,
#                 "askedAt": asked_at
#             }
#         )

#         return {
#             "answer": answer,
#             "documentId": document_id,
#             "question": question,
#             "queryId": query_id
#         }

#     except HTTPException as e:
#         raise e

#     except Exception as e:
#         print("ASK ERROR:", str(e))
#         raise HTTPException(status_code=500, detail=str(e))


# # =========================
# # HISTORY
# # =========================
# @app.get("/history/{documentId}")
# async def get_history(documentId: str):
#     try:
#         response = queries_table.scan()
#         items = response.get("Items", [])

#         filtered = [
#             item for item in items
#             if item.get("documentID") == documentId
#         ]

#         filtered.sort(key=lambda x: x.get("askedAt", ""), reverse=True)

#         return filtered

#     except Exception as e:
#         print("HISTORY ERROR:", str(e))
#         raise HTTPException(status_code=500, detail=str(e))


# # =========================
# # LAMBDA HANDLER
# # =========================
# handler = Mangum(app)