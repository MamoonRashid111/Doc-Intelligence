# groq_client.py

import requests

def ask_groq(document_text, question, api_key):

    try:

        url = "https://api.groq.com/openai/v1/chat/completions"

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }

        system_prompt = (
            "You are a helpful AI assistant. "
            "Answer ONLY from the provided document. "
            "If the answer is not present, say that clearly."
        )

        payload = {
            "model": "llama3-8b-8192",
            "messages": [
                {
                    "role": "system",
                    "content": system_prompt
                },
                {
                    "role": "user",
                    "content": f"Document:\n{document_text}\n\nQuestion:\n{question}"
                }
            ],
            "temperature": 0.2,
            "max_tokens": 1024
        }

        response = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=60
        )

        print("Groq Status:", response.status_code)
        print("Groq Raw Response:", response.text)

        response.raise_for_status()

        data = response.json()

        answer = data["choices"][0]["message"]["content"]

        return answer

    except Exception as e:

        return f"Error calling Groq API: {str(e)}"