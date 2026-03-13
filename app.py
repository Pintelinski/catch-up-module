from datetime import datetime
from flask import Flask, render_template, request, redirect, abort

SIZE_POINTS = {
    "small": 1,
    "medium": 3,
    "large": 5,
}
SIZE_RANK = {
    "small": 1,
    "medium": 2,
    "large": 3,
}
EXPERIMENTAL_MAX = 4

app = Flask(__name__)


def get_db():
    import mysql.connector

    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="Admin123!",
        database="zoo_app"
    )


def _now():
    return datetime.utcnow()


def _normalize_size(size):
    return (size or "").strip().lower()


def _normalize_diet(diet):
    return (diet or "").strip().lower()


def _size_points(size):
    return SIZE_POINTS.get((size or "").lower(), 0)


def _size_rank(size):
    return SIZE_RANK.get((size or "").lower(), 0)


@app.route("/")
def index():
    location = request.args.get("location", "").strip()
    size = _normalize_size(request.args.get("size"))
    diet = _normalize_diet(request.args.get("diet"))
    show_removed = request.args.get("removed")

    filters = {
        "location": location,
        "size": size,
        "diet": diet,
        "show_removed": bool(show_removed),
    }

    db = get_db()
    cursor = db.cursor(dictionary=True)

    query = "SELECT * FROM animals WHERE 1=1"
    params = []

    if not show_removed:
        query += " AND alive=TRUE"

    if location:
        query += " AND location=%s"
        params.append(location)

    if size:
        query += " AND size=%s"
        params.append(_size_points(size))

    if diet:
        query += " AND diet=%s"
        params.append(diet)

    cursor.execute(query, params)
    animals = cursor.fetchall()

    db.close()

    return render_template("index.html", animals=animals, filters=filters)


@app.route("/add", methods=["GET", "POST"])
def add():
    errors = []
    form_data = {}

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        size = _normalize_size(request.form.get("size"))
        diet = _normalize_diet(request.form.get("diet"))
        location = request.form.get("location", "").strip()
        gender = request.form.get("gender") or None
        dob = request.form.get("dateOfBirth") or None
        form_data = request.form

        if not name:
            errors.append("Name is required.")
        if size not in SIZE_POINTS:
            errors.append("Size must be small, medium, or large.")
        if diet not in {"carnivore", "herbivore"}:
            errors.append("Diet must be carnivore or herbivore.")
        if not location:
            errors.append("Location is required.")

        if not errors:
            db = get_db()
            cursor = db.cursor()
            cursor.execute(
                "SELECT 1 FROM animals WHERE LOWER(name)=LOWER(%s)",
                (name.lower(),)
            )
            if cursor.fetchone():
                errors.append("An animal with this name already exists.")
            else:
                now = _now()
                cursor.execute(
                    """
                    INSERT INTO animals
                    (name, size, diet, location, gender, dateOfBirth, alive, createdAt, updatedAt)
                    VALUES (%s, %s, %s, %s, %s, %s, TRUE, %s, %s)
                    """,
                    (name, _size_points(size), diet, location, gender, dob, now, now),
                )
                db.commit()
                db.close()
                return redirect("/")
            db.close()

    return render_template("add_animal.html", errors=errors, form=form_data)


@app.route("/animal/<int:animal_id>")
def animal_detail(animal_id):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM animals WHERE animalId=%s", (animal_id,))
    animal = cursor.fetchone()
    db.close()

    if not animal:
        abort(404)

    return render_template("animal_detail.html", animal=animal)


@app.route("/remove/<int:animal_id>")
def remove(animal_id):
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "UPDATE animals SET alive=FALSE, updatedAt=%s WHERE animalId=%s",
        (_now(), animal_id),
    )
    db.commit()
    db.close()

    return redirect("/")


@app.route("/transport")
def transport():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM animals WHERE alive=TRUE")
    animals = cursor.fetchall()
    db.close()

    plan = plan_transport(animals)
    return render_template("transport.html", plan=plan)




def plan_transport(animals, experimental_limit=EXPERIMENTAL_MAX):
    grouped = {}
    for animal in animals:
        location = (animal.get("location") or "").strip()
        if not location:
            continue
        grouped.setdefault(location, []).append(animal)

    result = []
    remaining_experimental = experimental_limit

    for location in sorted(grouped):
        wagons, used_experimental = _plan_location(grouped[location], remaining_experimental)
        remaining_experimental -= used_experimental
        result.append({"location": location, "wagons": wagons})

    return result


def _plan_location(animals, experimental_remaining):
    experimental_pairs, remainder, used = _extract_experimental_pairs(animals, experimental_remaining)
    wagons = []

    for pair in experimental_pairs:
        wagons.append({
            "type": "experimental",
            "points": sum(_size_points(a.get("size")) for a in pair),
            "animals": pair,
        })

    wagons.extend(_pack_standard_wagons(remainder))
    return wagons, used


def _extract_experimental_pairs(animals, experimental_remaining):
    if experimental_remaining <= 0:
        return [], animals[:], 0

    small_medium_carn = sorted(
        [a for a in animals if a.get("diet") == "carnivore" and _size_rank(a.get("size")) <= 2],
        key=lambda a: -_size_rank(a.get("size")),
    )
    small_medium_herb = sorted(
        [a for a in animals if a.get("diet") == "herbivore" and _size_rank(a.get("size")) <= 2],
        key=lambda a: -_size_rank(a.get("size")),
    )

    pairs = []
    used_ids = set()
    used = 0

    while used < experimental_remaining and small_medium_carn and small_medium_herb:
        carn = small_medium_carn.pop(0)
        herb = small_medium_herb.pop(0)
        pairs.append([carn, herb])
        used_ids.update({carn.get("animalId"), herb.get("animalId")})
        used += 1

    while used < experimental_remaining and len(small_medium_carn) >= 2:
        carn_a = small_medium_carn.pop(0)
        carn_b = small_medium_carn.pop(0)
        pairs.append([carn_a, carn_b])
        used_ids.update({carn_a.get("animalId"), carn_b.get("animalId")})
        used += 1

    remainder = [a for a in animals if a.get("animalId") not in used_ids]
    return pairs, remainder, used


def _pack_standard_wagons(animals):
    wagons = []

    for animal in sorted(animals, key=lambda a: -_size_points(a.get("size"))):
        for wagon in wagons:
            if _can_add_to_standard(wagon, animal):
                _add_to_standard_wagon(wagon, animal)
                break
        else:
            new_wagon = _create_standard_wagon()
            _add_to_standard_wagon(new_wagon, animal)
            wagons.append(new_wagon)

    return wagons


def _can_add_to_standard(wagon, animal):
    points = _size_points(animal.get("size"))
    if wagon["points"] + points > 10:
        return False

    if animal.get("diet") == "carnivore":
        if wagon["has_carnivore"]:
            return False
        if wagon["animals"]:
            for existing in wagon["animals"]:
                if _size_rank(existing.get("size")) <= _size_rank(animal.get("size")):
                    return False
    elif wagon["has_carnivore"]:
        if _size_rank(animal.get("size")) <= wagon["carnivore_size_rank"]:
            return False

    return True


def _add_to_standard_wagon(wagon, animal):
    wagon["animals"].append(animal)
    wagon["points"] += _size_points(animal.get("size"))

    if animal.get("diet") == "carnivore":
        wagon["has_carnivore"] = True
        wagon["carnivore_size_rank"] = max(wagon["carnivore_size_rank"], _size_rank(animal.get("size")))


def _create_standard_wagon():
    return {
        "type": "standard",
        "animals": [],
        "points": 0,
        "has_carnivore": False,
        "carnivore_size_rank": 0,
    }

if __name__ == "__main__":
    app.run(debug=True)