import chromadb

def check_chromadb(path="../alyx_db/chroma_db/chroma.sqlite3"):
    # Создаём клиент (по умолчанию хранит в ./chroma_db)
    client = chromadb.PersistentClient(path=path)

    # Получаем список коллекций
    collections = client.list_collections()
    print("Найдено коллекций:", len(collections))
    for c in collections:
        print(" -", c.name)

    # Проверим содержимое каждой коллекции
    for c in collections:
        collection = client.get_collection(c.name)
        print(f"\n=== Коллекция: {c.name} ===")
        
        # Возьмем до 5 записей
        results = collection.get(include=["documents", "embeddings", "metadatas"], limit=5)
        if not results["ids"]:
            print("   (пусто)")
            continue

        for i, _id in enumerate(results["ids"]):
            print(f"ID: {_id}")
            if "documents" in results and results["documents"]:
                print("Документ:", results["documents"][i][:120], "...")
            if "metadatas" in results and results["metadatas"]:
                print("Метадата:", results["metadatas"][i])
            print()

if __name__ == "__main__":
    check_chromadb("../alyx_db/chroma_db/chroma.sqlite3")  # укажи путь к своей папке с ChromaDB
