import copy
import json
import os

MISSING = object()

OPS = {
    "$gt": lambda a, b: a > b,
    "$gte": lambda a, b: a >= b,
    "$lt": lambda a, b: a < b,
    "$lte": lambda a, b: a <= b,
    "$ne": lambda a, b: a != b,
    "$in": lambda a, b: a in b,
}


class DBError(Exception):
    pass


class Database:
    def __init__(self, name, path):
        self.name = name
        self.path = path
        self.collections = {}
        self.next_id = 0
        self.last_plan = None

    @classmethod
    def connect(cls, path):
        if not isinstance(path, str) or not path.strip():
            raise DBError("Нужен путь к файлу БД")
        path = os.path.abspath(path)
        if os.path.isdir(path):
            raise DBError(f"{path} — это папка, а не файл БД")
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                db = cls(os.path.splitext(os.path.basename(path))[0], path)
                db.next_id = data["next_id"]
                for name, c in data["collections"].items():
                    db.collections[name] = {"indexes": {}, "docs": {d["_id"]: d for d in c["documents"]}}
                    for field in c.get("indexed_fields", []):
                        db.create_index(name, field)
            except (ValueError, OSError, KeyError, TypeError, AttributeError) as e:
                raise DBError(f"Не удалось прочитать файл БД {path}: {e}")
            return db
        return cls(os.path.splitext(os.path.basename(path))[0], path)

    def save(self):
        payload = {
            "next_id": self.next_id,
            "collections": {
                name: {
                    "indexed_fields": list(c["indexes"]),
                    "documents": list(c["docs"].values()),
                }
                for name, c in self.collections.items()
            },
        }
        folder = os.path.dirname(self.path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)
        return self.path

    def _get(self, name):
        if name not in self.collections:
            raise DBError(f"Коллекция {name!r} не найдена")
        return self.collections[name]

    def create_collection(self, name):
        if name in self.collections:
            raise DBError(f"Коллекция {name!r} уже есть")
        self.collections[name] = {"indexes": {}, "docs": {}}

    def drop_collection(self, name):
        self._get(name)
        del self.collections[name]

    def insert_one(self, name, doc):
        c = self._get(name)
        doc = self._clean(doc)
        if "_id" not in doc:
            while True:
                self.next_id += 1
                new_id = f"doc_{self.next_id}"
                if new_id not in c["docs"]:
                    break
            doc = {"_id": new_id, **doc}
        elif doc["_id"] in c["docs"]:
            raise DBError(f"Документ с _id={doc['_id']!r} уже есть в коллекции {name!r}")
        c["docs"][doc["_id"]] = doc
        self._index_add(c, doc)
        return doc["_id"]

    def insert_many(self, name, docs):
        c = self._get(name)
        if not isinstance(docs, (list, tuple)):
            raise DBError("Нужен список документов")
        cleaned = [self._clean(d) for d in docs]
        ids = [d["_id"] for d in cleaned if "_id" in d]
        if len(ids) != len(set(ids)):
            raise DBError("В пакете повторяются _id")
        for doc_id in ids:
            if doc_id in c["docs"]:
                raise DBError(f"Документ с _id={doc_id!r} уже есть в коллекции {name!r}")
        return [self.insert_one(name, d) for d in cleaned]

    def _clean(self, doc):
        if not isinstance(doc, dict):
            raise DBError("Документ должен быть словарём")
        try:
            doc = json.loads(json.dumps(doc, ensure_ascii=False, allow_nan=False))
        except (TypeError, ValueError) as e:
            raise DBError(f"Документ не подходит для JSON-хранения: {e}")
        if "_id" in doc and (not isinstance(doc["_id"], str) or not doc["_id"]):
            raise DBError("_id должен быть непустой строкой")
        return doc

    @staticmethod
    def _get_path(doc, path):
        for part in path.split("."):
            if not isinstance(doc, dict) or part not in doc:
                return MISSING
            doc = doc[part]
        return doc

    @staticmethod
    def _is_operators(cond):
        return isinstance(cond, dict) and bool(cond) and all(str(k).startswith("$") for k in cond)

    @staticmethod
    def _index_key(value):
        if isinstance(value, (str, int, float, bool, type(None))):
            return value
        return json.dumps(value, ensure_ascii=False, sort_keys=True)

    def _index_add(self, c, doc):
        for field, index in c["indexes"].items():
            value = self._get_path(doc, field)
            if value is not MISSING:
                index.setdefault(self._index_key(value), []).append(doc["_id"])

    def _index_remove(self, c, doc):
        for field, index in c["indexes"].items():
            value = self._get_path(doc, field)
            if value is not MISSING:
                key = self._index_key(value)
                if key in index:
                    index[key].remove(doc["_id"])
                    if not index[key]:
                        del index[key]

    def _check_query(self, query):
        if not isinstance(query, dict):
            raise DBError("Фильтр должен быть словарём")
        for cond in query.values():
            if self._is_operators(cond):
                for op in cond:
                    if op not in OPS:
                        raise DBError(f"Неизвестный оператор {op!r}")

    def _match(self, doc, query):
        for field, cond in query.items():
            value = self._get_path(doc, field)
            if self._is_operators(cond):
                for op, arg in cond.items():
                    try:
                        ok = OPS[op](value, arg) if value is not MISSING else op == "$ne"
                    except TypeError:
                        ok = False
                    if not ok:
                        return False
            elif value is MISSING or value != cond:
                return False
        return True

    def find(self, name, query=None):
        c = self._get(name)
        if query is None:
            query = {}
        self._check_query(query)
        for field, cond in query.items():
            if field in c["indexes"] and not self._is_operators(cond):
                ids = c["indexes"][field].get(self._index_key(cond), [])
                docs = [c["docs"][i] for i in ids if i in c["docs"]]
                self.last_plan = f"индекс {field!r}: {len(docs)} кандидатов"
                break
        else:
            docs = list(c["docs"].values())
            self.last_plan = f"перебор: {len(docs)} документов"
        return [copy.deepcopy(d) for d in docs if self._match(d, query)]

    def update(self, name, query, changes):
        c = self._get(name)
        if query is None:
            query = {}
        self._check_query(query)
        if not isinstance(changes, dict) or not changes:
            raise DBError("Нужен непустой словарь изменений")
        for path in changes:
            parts = path.split(".") if isinstance(path, str) else []
            if not parts or path.startswith("$") or "_id" in parts or "" in parts:
                raise DBError(f"Нельзя обновлять поле {path!r}")
        changes = self._clean(changes)
        count = 0
        for doc in c["docs"].values():
            if not self._match(doc, query):
                continue
            self._index_remove(c, doc)
            for path, value in changes.items():
                target = doc
                parts = path.split(".")
                for part in parts[:-1]:
                    if not isinstance(target.get(part), dict):
                        target[part] = {}
                    target = target[part]
                target[parts[-1]] = copy.deepcopy(value)
            self._index_add(c, doc)
            count += 1
        return count

    def delete(self, name, query=None):
        c = self._get(name)
        if query is None:
            query = {}
        self._check_query(query)
        ids = [i for i, d in c["docs"].items() if self._match(d, query)]
        for i in ids:
            self._index_remove(c, c["docs"].pop(i))
        return len(ids)

    def create_index(self, name, field):
        c = self._get(name)
        index = {}
        for doc in c["docs"].values():
            value = self._get_path(doc, field)
            if value is not MISSING:
                index.setdefault(self._index_key(value), []).append(doc["_id"])
        c["indexes"][field] = index
        return index

    def get_index(self, name, field):
        c = self._get(name)
        if field not in c["indexes"]:
            raise DBError(f"Индекса по полю {field!r} нет")
        return copy.deepcopy(c["indexes"][field])


connect = Database.connect
