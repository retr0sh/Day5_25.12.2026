import os
import sys

from minidb import DBError, connect

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "demo_data")
PATH = os.path.join(DATA, "university.json")

RAW = [
    ("Анна Смирнова", 20, "ИС-21", 5, 5, "Москва"),
    ("Иван Петров", 21, "ИС-21", 4, 5, "Санкт-Петербург"),
    ("Мария Кузнецова", 19, "ИС-21", 5, 4, "Казань"),
    ("Дмитрий Соколов", 22, "ИС-22", 3, 4, "Москва"),
    ("Екатерина Попова", 20, "ИС-21", 4, 4, "Новосибирск"),
    ("Алексей Лебедев", 23, "ПМ-21", 4, 3, "Екатеринбург"),
    ("Ольга Козлова", 19, "ПМ-21", 5, 5, "Москва"),
    ("Сергей Новиков", 21, "ПМ-21", 3, 3, "Самара"),
    ("Наталья Морозова", 20, "ПМ-22", 5, 4, "Москва"),
    ("Андрей Волков", 22, "ИС-22", 4, 3, "Нижний Новгород"),
    ("Татьяна Соловьёва", 18, "ИС-21", 4, 5, "Москва"),
    ("Павел Васильев", 20, "ИС-22", 3, 2, "Челябинск"),
    ("Ирина Зайцева", 21, "ПМ-22", 5, 5, "Ростов-на-Дону"),
    ("Максим Павлов", 23, "ИС-22", 2, 3, "Уфа"),
    ("Светлана Семёнова", 19, "ЭК-21", 4, 4, "Москва"),
    ("Роман Голубев", 24, "ЭК-21", 3, 3, "Красноярск"),
    ("Юлия Виноградова", 20, "ЭК-21", 4, 5, "Москва"),
    ("Артём Богданов", 21, "ИС-22", 3, 4, "Пермь"),
    ("Ксения Воробьёва", 18, "ПМ-21", 5, 5, "Воронеж"),
    ("Никита Фёдоров", 22, "ПМ-22", 4, 4, "Москва"),
    ("Алина Михайлова", 19, "ПМ-22", 4, 5, "Тюмень"),
    ("Владислав Беляев", 25, "ЭК-21", 2, 2, "Иркутск"),
    ("Полина Тарасова", 20, "ЭК-21", 5, 4, "Махачкала"),
    ("Глеб Комаров", 23, "ПМ-21", 3, 4, "Тула"),
    ("Вероника Орлова", 21, "ПМ-22", 4, 5, "Калуга"),
]

STUDENTS = [
    {"name": n, "age": a, "group": g, "grades": {"math": m, "cs": c}, "city": city}
    for n, a, g, m, c, city in RAW
]

COURSES = [
    {"title": "Математический анализ", "teacher": "Иванова Т. П.", "credits": 4, "semester": 1},
    {"title": "Программирование на Python", "teacher": "Смирнов А. В.", "credits": 5, "semester": 1},
    {"title": "Дискретная математика", "teacher": "Громов И. С.", "credits": 3, "semester": 1},
    {"title": "Статистика", "teacher": "Захарова Е. Н.", "credits": 3, "semester": 2},
    {"title": "Базы данных", "teacher": "Павлов Д. К.", "credits": 5, "semester": 3},
    {"title": "Алгоритмы и структуры данных", "teacher": "Орлова М. В.", "credits": 4, "semester": 3},
    {"title": "Операционные системы", "teacher": "Белова О. А.", "credits": 4, "semester": 4},
    {"title": "Веб-технологии", "teacher": "Крылов С. Р.", "credits": 3, "semester": 4},
]

FAILED = []


def check(ok, label):
    print(("[OK] " if ok else "[FAIL] ") + label)
    if not ok:
        FAILED.append(label)


def try_error(action):
    try:
        action()
    except DBError as e:
        return str(e)
    return None


def names(docs):
    return [d["name"] for d in docs]


def main():
    os.makedirs(DATA, exist_ok=True)
    if os.path.exists(PATH):
        os.remove(PATH)

    print("1. Создание БД и наполнение")
    db = connect(PATH)
    db.create_collection("students")
    db.create_collection("courses")
    s_ids = db.insert_many("students", STUDENTS)
    c_ids = db.insert_many("courses", COURSES[:7]) + [db.insert_one("courses", COURSES[7])]
    print(f"students: {len(s_ids)} документов (_id {s_ids[0]}…{s_ids[-1]})")
    print(f"courses: {len(c_ids)} документов (_id {c_ids[0]}…{c_ids[-1]})")
    print("пример:", db.find("students", {"name": "Анна Смирнова"})[0])
    db.save()
    print(f"save(): {os.path.getsize(PATH)} байт на диске\n")

    print("2. Поиск, обновление, удаление")
    print("age == 20:", names(db.find("students", {"age": 20})))
    print("grades.math == 5:", names(db.find("students", {"grades.math": 5})))
    print("age > 22:", names(db.find("students", {"age": {"$gt": 22}})))
    print("cs < 3:", names(db.find("students", {"grades.cs": {"$lt": 3}})))
    print("group != 'ИС-21' и age < 20:", names(db.find("students", {"group": {"$ne": "ИС-21"}, "age": {"$lt": 20}})))

    n = db.update("students", {"name": "Иван Петров"}, {"group": "ИС-22", "grades.cs": 4})
    ivan = db.find("students", {"name": "Иван Петров"})[0]
    print("update Иван Петров:", n, "->", ivan)
    check(n == 1 and ivan["grades"] == {"math": 4, "cs": 4} and ivan["age"] == 21, "обновлены только указанные поля")

    n = db.delete("students", {"age": {"$gt": 23}})
    print("delete age > 23:", n)
    check(n == 2 and len(db.find("students")) == 23, "удалены 2 студента, осталось 23")
    print()

    print("3. Индекс и атомарное сохранение")
    db.create_index("students", "age")
    print("индекс age:", db.get_index("students", "age"))
    found = db.find("students", {"age": 20})
    print("план age == 20:", db.last_plan)
    check(len(found) == 6 and db.last_plan.startswith("индекс"), "поиск по age идёт через индекс")
    db.find("students", {"age": {"$gt": 20}})
    print("план age > 20:", db.last_plan)
    db.save()
    check(not os.path.exists(PATH + ".tmp"), "после save() временный файл удалён")
    print()

    print("4. Повторное открытие")
    db = connect(PATH)
    print("коллекции:", list(db.collections))
    print("студентов:", len(db.find("students")), "| курсов:", len(db.find("courses")))
    print("Иван Петров:", db.find("students", {"name": "Иван Петров"})[0])
    found = db.find("students", {"age": 20})
    print("план age == 20 после перезапуска:", db.last_plan)
    check(len(found) == 6 and db.last_plan.startswith("индекс"), "данные и индекс сохранились")
    check(db.find("students", {"age": {"$gt": 23}}) == [], "удалённые документы не вернулись")
    print()

    print("5. Обработка ошибок")
    cases = [
        ("нет коллекции", lambda: db.find("teachers")),
        ("дубликат _id", lambda: db.insert_one("students", {"_id": "doc_1", "name": "Клон"})),
        ("документ не словарь", lambda: db.insert_one("students", ["x"])),
        ("недопустимый тип", lambda: db.insert_one("students", {"name": object()})),
        ("неизвестный оператор", lambda: db.find("students", {"age": {"$eq": 20}})),
        ("изменить _id", lambda: db.update("students", {}, {"_id": "new"})),
        ("индекса нет", lambda: db.get_index("students", "name")),
        ("коллекция уже есть", lambda: db.create_collection("students")),
    ]
    for label, action in cases:
        message = try_error(action)
        check(message is not None, f"{label}: {message}")

    empty = os.path.join(DATA, "empty.json")
    open(empty, "w").close()
    check(list(connect(empty).collections) == [], "пустой файл открылся как новая БД")

    broken = os.path.join(DATA, "broken.json")
    with open(broken, "w", encoding="utf-8") as f:
        f.write("не json")
    message = try_error(lambda: connect(broken))
    check(message is not None, f"повреждённый файл: {message}")

    print()
    if FAILED:
        print("Провалено проверок:", len(FAILED))
        return 1
    print("Все проверки пройдены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
