from multi_agent_ai_data_analyst.database.config import DatabaseSettings
from multi_agent_ai_data_analyst.database.engine import create_database_engine
from multi_agent_ai_data_analyst.database.executor import (
    create_read_only_query_executor,
)
from multi_agent_ai_data_analyst.knowledge.embeddings import OllamaEmbeddingClient
from multi_agent_ai_data_analyst.knowledge.retrieval import KnowledgeRetriever
from multi_agent_ai_data_analyst.mcp_server import create_mcp_server


def main() -> None:
    settings = DatabaseSettings.from_environment()
    engine = create_database_engine(settings)

    try:
        executor = create_read_only_query_executor(engine)
        embedding_client = OllamaEmbeddingClient()
        retriever = KnowledgeRetriever(engine, embedding_client)
        server = create_mcp_server(executor, retriever)
        server.run()
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
