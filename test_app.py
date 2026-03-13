from app import plan_transport


def _make_animal(animal_id, name, location, size, diet):
    return {
        "animalId": animal_id,
        "name": name,
        "location": location,
        "size": size,
        "diet": diet,
        "alive": True,
    }


def test_transport_uses_experimental_for_small_carnivore_and_herbivore():
    animals = [
        _make_animal(1, "Saber", "North", "small", "carnivore"),
        _make_animal(2, "Leaf", "North", "small", "herbivore"),
    ]

    plan = plan_transport(animals)
    assert len(plan) == 1
    wagons = plan[0]["wagons"]
    assert len(wagons) == 1
    assert wagons[0]["type"] == "experimental"
    animal_ids = {a["animalId"] for a in wagons[0]["animals"]}
    assert animal_ids == {1, 2}


def test_standard_wagon_packs_multiple_herbivores_into_one_wagon():
    animals = [
        _make_animal(1, "Herbie", "South", "small", "herbivore"),
        _make_animal(2, "Mids", "South", "medium", "herbivore"),
        _make_animal(3, "Big", "South", "large", "herbivore"),
    ]

    plan = plan_transport(animals)
    assert len(plan) == 1
    wagons = [w for w in plan[0]["wagons"] if w["type"] == "standard"]
    assert len(wagons) == 1
    assert len(wagons[0]["animals"]) == 3
    assert wagons[0]["points"] == 9


def test_experimental_limit_caps_number_of_special_wagons():
    animals = []
    for i in range(1, 7):
        animals.append(_make_animal(i, f"Carn{i}", "East", "small", "carnivore"))
        animals.append(_make_animal(10 + i, f"Herb{i}", "East", "small", "herbivore"))

    plan = plan_transport(animals)
    experimental_count = sum(
        1
        for location in plan
        for wagon in location["wagons"]
        if wagon["type"] == "experimental"
    )

    assert experimental_count == 4
