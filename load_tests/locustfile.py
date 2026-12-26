"""
KNOVI-AI Locust Load Testing Suite (70+ Concurrent Users Target)

Run headless against a live backend:
  locust -f load_tests/locustfile.py --headless -u 70 -r 10 -t 2m --host http://localhost:8000 --csv load_tests/results

Scenarios covered:
1. Simultaneous registration & login
2. Dashboard stats & activity
3. Document listing & previously processed retrieval
4. Semantic search
5. RAG chat queries
6. Concurrent document upload (TXT)
7. Knowledge graph read & exploration
"""

import io
import random
import uuid
from locust import HttpUser, between, task


class KnoviUser(HttpUser):
    wait_time = between(1.0, 3.0)

    def on_start(self):
        uid = uuid.uuid4().hex[:8]
        self.email = f"load_{uid}@knovi.app"
        self.password = "LoadTestPass#123"
        self.headers = {}
        self.doc_ids = []

        # Register (or login if already exists)
        resp = self.client.post(
            "/auth/register",
            json={"full_name": f"Load User {uid}", "email": self.email, "password": self.password},
            name="/auth/register",
        )
        if resp.status_code == 201:
            token = resp.json().get("access_token")
            self.headers = {"Authorization": f"Bearer {token}"}
        else:
            login = self.client.post(
                "/auth/login",
                json={"email": self.email, "password": self.password},
                name="/auth/login",
            )
            if login.status_code == 200:
                token = login.json().get("access_token")
                self.headers = {"Authorization": f"Bearer {token}"}

        # Seed one lightweight document for search/RAG/graph tasks
        if self.headers:
            sample = (
                b"Machine Learning and Neural Networks power modern Semantic Search. "
                b"KNOVI-AI uses FastAPI, MongoDB Atlas, FAISS, and Groq Cloud API "
                b"to build Knowledge Graphs for personal research productivity."
            )
            up = self.client.post(
                "/documents/upload",
                files={"files": (f"seed_{uid}.txt", io.BytesIO(sample), "text/plain")},
                headers=self.headers,
                name="/documents/upload",
            )
            if up.status_code == 202:
                uploaded = up.json().get("uploaded", [])
                if uploaded:
                    self.doc_ids.append(uploaded[0]["id"])

    @task(4)
    def view_dashboard(self):
        self.client.get("/dashboard/stats", headers=self.headers, name="/dashboard/stats")

    @task(3)
    def list_documents(self):
        res = self.client.get("/documents", headers=self.headers, name="/documents")
        if res.status_code == 200:
            docs = res.json().get("documents", [])
            if docs:
                self.doc_ids = [d["id"] for d in docs[:5]]

    @task(2)
    def retrieve_document(self):
        if not self.doc_ids:
            return
        doc_id = random.choice(self.doc_ids)
        self.client.get(f"/documents/{doc_id}", headers=self.headers, name="/documents/{id}")

    @task(3)
    def browse_graph(self):
        self.client.get("/graph", headers=self.headers, name="/graph")

    @task(2)
    def semantic_search(self):
        queries = [
            "machine learning neural networks",
            "knowledge graph semantic search",
            "FastAPI MongoDB Atlas",
        ]
        self.client.post(
            "/search/semantic",
            json={"query": random.choice(queries), "top_k": 5},
            headers=self.headers,
            name="/search/semantic",
        )

    @task(1)
    def rag_query(self):
        self.client.post(
            "/chat",
            json={"message": "What technologies are used by KNOVI-AI?"},
            headers=self.headers,
            name="/chat",
        )

    @task(1)
    def view_insights(self):
        self.client.get("/insights", headers=self.headers, name="/insights")

    @task(1)
    def health_check(self):
        self.client.get("/health", name="/health")
