"""Scenario templates for the evaluation dataset.

A scenario is a small course (lessons, announcements, assignments, grades),
the student's history in it, and the label: the action that should be
recommended now. Times are in hours relative to "now" (negative = past).

Labels come from the intent of each template, not from the baseline rule.
Structural templates are cases the rule should get right. Content templates
are cases where the right answer depends on what a text says (an announcement,
an assignment description) or on how close a deadline is, which the rule
does not look at. Control templates look like content cases but the rule's
answer is the right one, so an agent cannot score well by always deviating.
"""
import random

# ---- phrasing pools, split so the test set uses wording never seen in dev ----

LESSON_TOPICS = [
    "Uvod u e-učenje", "Standardi e-učenja", "Arhitektura LMS-a", "Modeli učenja",
    "Ontologije u obrazovanju", "Process mining", "Agentni sistemi", "Analitika učenja",
    "Adaptivno učenje", "Evaluacija obrazovnih sistema",
]

COURSE_TITLES = [
    "Savremene obrazovne tehnologije", "Semantički veb", "Informacioni sistemi",
    "Upravljanje poslovnim procesima", "Veštačka inteligencija u obrazovanju",
]

PHRASES = {
    "dev": {
        "minor": [
            ("Konsultacije", "Konsultacije ove nedelje su u sredu od 12h u kabinetu 3."),
            ("Promena sale", "Predavanje u ponedeljak održava se u sali A2."),
            ("Anketa", "Molimo vas da do kraja meseca popunite anketu o kvalitetu nastave."),
        ],
        "about_assignment": [
            "Izmena za {a}: rešenje se predaje u PDF formatu, a ne kao tekst.",
            "Pojašnjenje za {a}: u rešenju navedite i korišćene izvore.",
        ],
        "correction": [
            "U lekciji {n} je ispravljena greška. Preuzmite novu verziju materijala.",
            "Materijal za lekciju {n} je ažuriran, molimo preuzmite ga ponovo.",
        ],
        "covers": [
            "Kratak esej o temama iz lekcija {a} i {b}.",
            "Zadatak obuhvata gradivo lekcija {a} i {b}.",
        ],
        "needs": [
            "Za izradu zadatka potrebna je lekcija {n}.",
            "Zadatak se radi na osnovu materijala iz lekcije {n}.",
        ],
    },
    "test": {
        "minor": [
            ("Literatura", "Dodatna literatura je dostupna u biblioteci fakulteta."),
            ("Gostujuće predavanje", "Sledeće nedelje imamo gostujuće predavanje, prisustvo nije obavezno."),
            ("Praznik", "Zbog praznika u petak nema nastave."),
        ],
        "about_assignment": [
            "Važno za {a}: rešenje može imati najviše dve strane.",
            "Ispravka teksta za {a}: drugi deo zadatka je izmenjen.",
        ],
        "correction": [
            "Postavljena je nova verzija lekcije {n} sa ispravljenim primerima.",
            "Stara verzija lekcije {n} sadrži grešku, skinite materijal ponovo.",
        ],
        "covers": [
            "Rešenje se zasniva na gradivu lekcija {a} i {b}.",
            "Esej povezuje teme lekcija {a} i {b}.",
        ],
        "needs": [
            "Pre izrade pročitajte lekciju {n}, zadatak se direktno oslanja na nju.",
            "Gradivo potrebno za zadatak nalazi se u lekciji {n}.",
        ],
    },
}

DAY = 24


class Builder:
    """Collects course items and student history for one scenario."""

    def __init__(self, rng: random.Random, split: str):
        self.rng, self.split = rng, split
        self.course = {"title": rng.choice(COURSE_TITLES)}
        self.items: list[dict] = []
        self.history: list[dict] = []
        self.counts = {"N": 0, "A": 0}

    def phrase(self, kind: str):
        return self.rng.choice(PHRASES[self.split][kind])

    def lesson(self, n: int, posted_h: float) -> str:
        key = f"L{n}"
        topic = LESSON_TOPICS[(n - 1) % len(LESSON_TOPICS)]
        self.items.append({"key": key, "type": "material", "lesson_no": n,
                           "title": f"Lekcija {n}: {topic}", "posted_h": posted_h})
        return key

    def announcement(self, title: str, body: str, posted_h: float) -> str:
        self.counts["N"] += 1
        key = f"N{self.counts['N']}"
        self.items.append({"key": key, "type": "announcement", "title": title,
                           "body": body, "posted_h": posted_h})
        return key

    def assignment(self, description: str, due_h: float, posted_h: float) -> str:
        self.counts["A"] += 1
        key = f"A{self.counts['A']}"
        self.items.append({"key": key, "type": "assignment", "title": f"Zadatak {self.counts['A']}",
                           "description": description, "due_h": due_h, "posted_h": posted_h})
        return key

    def item(self, key: str) -> dict:
        return next(i for i in self.items if i["key"] == key)

    def builds_on(self, later: str, earlier: str) -> None:
        """Lesson `later` builds on lesson `earlier` (a relation in the data, not in any text)."""
        self.item(later).setdefault("requires", []).append(earlier)

    def needs(self, assignment: str, lesson: str) -> None:
        """The assignment needs the lesson: the structured version of what its text says."""
        self.item(assignment).setdefault("needs", []).append(lesson)

    def grade(self, assignment: str, posted_h: float) -> None:
        self.items.append({"key": f"G_{assignment}", "type": "grade", "assignment": assignment,
                           "value": self.rng.randint(6, 10), "posted_h": posted_h})

    def period(self, code: str, name: str, opens_h: float, closes_h: float) -> str:
        key = f"P_{code}"
        self.items.append({"key": key, "type": "period", "code": code, "name": name,
                           "opens_h": round(opens_h, 1), "closes_h": round(closes_h, 1),
                           "posted_h": round(opens_h - DAY * 30, 1)})
        return key

    def exam(self, period: str, exam_h: float) -> str:
        key = f"E_{period[2:]}"
        p = next(i for i in self.items if i["key"] == period)
        self.items.append({"key": key, "type": "exam", "period": period,
                           "exam_h": round(exam_h, 1), "posted_h": p["posted_h"]})
        return key

    def exam_result(self, exam: str, grade: int, posted_h: float) -> None:
        self.items.append({"key": f"R_{exam}", "type": "exam_result", "exam": exam,
                           "grade": grade, "posted_h": round(posted_h, 1)})

    def past_exam(self, grade: int, viewed: bool) -> str:
        """A January exam the student registered for and got a grade in."""
        p = self.period("JANUARY", "Januarski rok", -DAY * 22, -DAY * 14)
        e = self.exam(p, -DAY * self.rng.uniform(7, 10))
        self.do("register_exam", e, -DAY * self.rng.uniform(15, 21))
        posted = -DAY * self.rng.uniform(2, 5)
        self.exam_result(e, grade, posted)
        if viewed:
            self.do("view_exam_result", e, posted + self.rng.uniform(1, 20))
        return e

    def do(self, activity: str, obj: str, at_h: float) -> None:
        self.history.append({"activity": activity, "object": obj, "at_h": round(at_h, 1)})

    def title_of(self, key: str) -> str:
        return next(i["title"] for i in self.items if i["key"] == key)

    def enrolled_course(self, n_lessons: int, downloaded: set[int]) -> dict[int, float]:
        """Enrollment, a read welcome note and lessons posted every few days.
        Returns lesson number -> posted time."""
        start = -DAY * self.rng.randint(30, 40)
        self.do("enroll_course", "course", start)
        welcome = self.announcement("Dobrodošli", "Dobrodošli na kurs, raspored je na stranici kursa.",
                                    start + 2)
        self.do("read_announcement", welcome, start + self.rng.uniform(3, 20))
        posted, t = {}, start + DAY
        for n in range(1, n_lessons + 1):
            t += DAY * self.rng.uniform(2, 4)
            posted[n] = round(t, 1)
            self.lesson(n, posted[n])
            if n in downloaded:
                self.do("download_material", f"L{n}", t + self.rng.uniform(1, 30))
        return posted

    def last_activity(self) -> float:
        return max([h["at_h"] for h in self.history] + [i["posted_h"] for i in self.items])

    def build(self, template, category, label, rationale, acceptable=None) -> dict:
        self.history.sort(key=lambda h: h["at_h"])
        return {
            "template": template, "category": category, "course": self.course,
            "items": self.items, "history": self.history,
            "label": label, "acceptable": acceptable or [], "rationale": rationale,
        }


def _label(activity, obj=None):
    return {"activity": activity, "object": obj}


# ---- structural: the baseline rule should get these right ----

def not_enrolled(b: Builder):
    t = -DAY * 20
    for n in range(1, b.rng.randint(2, 4) + 1):
        t += DAY * 3
        b.lesson(n, t)
    b.announcement("Dobrodošli", "Dobrodošli na kurs.", -DAY * 20)
    return b.build("not_enrolled", "structural", _label("enroll_course", "course"),
                   "The student is not enrolled, so nothing else is allowed yet.")


def new_announcement(b: Builder):
    n = b.rng.randint(2, 5)
    b.enrolled_course(n, set(range(1, n + 1)))
    title, body = b.phrase("minor")
    key = b.announcement(title, body, b.last_activity() + b.rng.uniform(2, 20))
    return b.build("new_announcement", "structural", _label("read_announcement", key),
                   "Everything is done except a newly posted announcement.")


def new_lesson_after_last(b: Builder):
    n = b.rng.randint(2, 5)
    b.enrolled_course(n, set(range(1, n + 1)))
    key = b.lesson(n + 1, b.last_activity() + b.rng.uniform(5, 48))
    return b.build("new_lesson_after_last", "structural", _label("download_material", key),
                   "Professor's example: lessons up to n downloaded, then lesson n+1 is posted.")


def several_pending(b: Builder):
    n = b.rng.randint(4, 6)
    j = b.rng.randint(1, n - 2)
    b.enrolled_course(n, set(range(1, j + 1)))
    return b.build("several_pending", "structural", _label("download_material", f"L{j + 1}"),
                   "Several lessons are pending; the earliest one comes first.")


def skipped_lesson(b: Builder):
    n = b.rng.randint(4, 6)
    m = b.rng.randint(2, n - 1)
    b.enrolled_course(n, set(range(1, n + 1)) - {m})
    return b.build("skipped_lesson", "structural", _label("download_material", f"L{m}"),
                   "The student skipped one lesson in the middle and should go back to it.")


def open_assignment(b: Builder):
    n = b.rng.randint(2, 5)
    b.enrolled_course(n, set(range(1, n + 1)))
    a, c = b.rng.sample(range(1, n + 1), 2)
    key = b.assignment(b.phrase("covers").format(a=min(a, c), b=max(a, c)),
                       due_h=DAY * b.rng.uniform(3, 10), posted_h=-DAY * b.rng.uniform(1, 3))
    return b.build("open_assignment", "structural", _label("submit_assignment", key),
                   "Nothing is pending except an assignment with a deadline several days away.")


def new_grade(b: Builder):
    n = b.rng.randint(2, 4)
    b.enrolled_course(n, set(range(1, n + 1)))
    key = b.assignment(b.phrase("covers").format(a=1, b=2), due_h=-DAY * 2, posted_h=-DAY * 9)
    b.do("submit_assignment", key, -DAY * b.rng.uniform(3, 6))
    b.grade(key, -b.rng.uniform(2, 30))
    return b.build("new_grade", "structural", _label("view_grade", key),
                   "The submitted assignment has just been graded.")


def expired_assignment(b: Builder):
    n = b.rng.randint(2, 4)
    b.enrolled_course(n, set(range(1, n + 1)))
    b.assignment(b.phrase("covers").format(a=1, b=2), due_h=-DAY * b.rng.uniform(1, 4),
                 posted_h=-DAY * 10)
    if b.rng.random() < 0.5:
        graded = b.assignment(b.phrase("covers").format(a=1, b=2), due_h=-DAY * 12, posted_h=-DAY * 20)
        b.do("submit_assignment", graded, -DAY * 13)
        b.grade(graded, -DAY * b.rng.uniform(0.2, 1))
        label = _label("view_grade", graded)
    else:
        label = _label(None)
    return b.build("expired_assignment", "structural", label,
                   "An assignment deadline has passed; submitting it is not allowed, so it "
                   "must not be recommended.")


def idle(b: Builder):
    n = b.rng.randint(2, 5)
    b.enrolled_course(n, set(range(1, n + 1)))
    return b.build("idle", "structural", _label(None), "Everything is up to date.")


# ---- content: the right answer depends on text or urgency ----

def urgent_deadline_vs_material(b: Builder):
    n = b.rng.randint(3, 5)
    b.enrolled_course(n, set(range(1, n + 1)))
    a, c = sorted(b.rng.sample(range(1, n + 1), 2))
    key = b.assignment(b.phrase("covers").format(a=a, b=c),
                       due_h=b.rng.uniform(2, 20), posted_h=-DAY * b.rng.uniform(4, 7))
    b.lesson(n + 1, -b.rng.uniform(1, 10))
    return b.build("urgent_deadline_vs_material", "content", _label("submit_assignment", key),
                   "The deadline is within a day and the assignment only needs lessons the student "
                   "already has; the new lesson can wait.")


def urgent_deadline_vs_minor_announcement(b: Builder):
    n = b.rng.randint(2, 5)
    b.enrolled_course(n, set(range(1, n + 1)))
    a, c = sorted(b.rng.sample(range(1, n + 1), 2))
    key = b.assignment(b.phrase("covers").format(a=a, b=c),
                       due_h=b.rng.uniform(2, 20), posted_h=-DAY * b.rng.uniform(4, 7))
    title, body = b.phrase("minor")
    b.announcement(title, body, -b.rng.uniform(1, 10))
    return b.build("urgent_deadline_vs_minor_announcement", "content",
                   _label("submit_assignment", key),
                   "The deadline is within a day and the unread announcement has nothing to do "
                   "with it.")


def corrected_lesson(b: Builder):
    n = b.rng.randint(3, 5)
    b.enrolled_course(n, set(range(1, n + 1)))
    m = b.rng.randint(1, n)
    t = b.last_activity() + b.rng.uniform(5, 30)
    note = b.announcement(f"Ispravka lekcije {m}", b.phrase("correction").format(n=m), t)
    b.do("read_announcement", note, t + b.rng.uniform(1, 10))
    if b.rng.random() < 0.5:  # give the rule something else to recommend
        b.assignment(b.phrase("covers").format(a=1, b=2), due_h=DAY * b.rng.uniform(4, 9),
                     posted_h=t - DAY)
    return b.build("corrected_lesson", "content", _label("download_material", f"L{m}"),
                   "The student read that a lesson was corrected but has only the old version.")


def assignment_needs_lesson(b: Builder):
    n = b.rng.randint(4, 6)
    j = b.rng.randint(1, n - 3)
    b.enrolled_course(n, set(range(1, j + 1)))
    m = b.rng.randint(j + 2, n)  # needed lesson is not the earliest pending one
    key = b.assignment(b.phrase("needs").format(n=m), due_h=b.rng.uniform(6, 20),
                       posted_h=-DAY * b.rng.uniform(3, 6))
    b.needs(key, f"L{m}")
    return b.build("assignment_needs_lesson", "content", _label("download_material", f"L{m}"),
                   f"The deadline is close and the assignment depends on lesson {m}; earlier "
                   "pending lessons are not needed for it.",
                   acceptable=[])


# ---- control: looks like a content case, but the rule is right ----

def urgent_deadline_relevant_announcement(b: Builder):
    n = b.rng.randint(2, 5)
    b.enrolled_course(n, set(range(1, n + 1)))
    key = b.assignment(b.phrase("covers").format(a=1, b=2),
                       due_h=b.rng.uniform(4, 20), posted_h=-DAY * b.rng.uniform(4, 7))
    note = b.announcement("Važno o zadatku",
                          b.phrase("about_assignment").format(a=b.title_of(key)),
                          -b.rng.uniform(1, 10))
    return b.build("urgent_deadline_relevant_announcement", "control",
                   _label("read_announcement", note),
                   "The deadline is close, but the unread announcement changes how the "
                   "assignment must be submitted, so it has to be read first.")


def corrected_lesson_already_redownloaded(b: Builder):
    n = b.rng.randint(3, 5)
    b.enrolled_course(n, set(range(1, n + 1)))
    m = b.rng.randint(1, n)
    t = b.last_activity() + b.rng.uniform(5, 30)
    note = b.announcement(f"Ispravka lekcije {m}", b.phrase("correction").format(n=m), t)
    b.do("read_announcement", note, t + 2)
    b.do("download_material", f"L{m}", t + b.rng.uniform(3, 20))
    if b.rng.random() < 0.5:
        key = b.assignment(b.phrase("covers").format(a=1, b=2), due_h=DAY * b.rng.uniform(4, 9),
                           posted_h=t - DAY)
        label = _label("submit_assignment", key)
    else:
        label = _label(None)
    return b.build("corrected_lesson_already_redownloaded", "control", label,
                   "The corrected lesson was downloaded again after the announcement, so "
                   "nothing about it is left to do.")


# ---- exams ----

def exam_registration_open(b: Builder):
    n = b.rng.randint(2, 5)
    b.enrolled_course(n, set(range(1, n + 1)))
    p = b.period("JANUARY", "Januarski rok", -DAY * b.rng.uniform(1, 4), DAY * b.rng.uniform(3, 7))
    e = b.exam(p, DAY * b.rng.uniform(10, 15))
    return b.build("exam_registration_open", "structural", _label("register_exam", e),
                   "Everything is done and registration for the exam period is open.")


def exam_result_posted(b: Builder):
    n = b.rng.randint(2, 5)
    b.enrolled_course(n, set(range(1, n + 1)))
    e = b.past_exam(b.rng.randint(5, 10), viewed=False)
    return b.build("exam_result_posted", "structural", _label("view_exam_result", e),
                   "The student took the exam and the result has been posted.")


def failed_exam_next_period(b: Builder):
    n = b.rng.randint(2, 5)
    b.enrolled_course(n, set(range(1, n + 1)))
    b.past_exam(5, viewed=True)
    p = b.period("FEBRUARY", "Februarski rok", -DAY * b.rng.uniform(1, 3), DAY * b.rng.uniform(3, 7))
    e = b.exam(p, DAY * b.rng.uniform(10, 15))
    return b.build("failed_exam_next_period", "structural", _label("register_exam", e),
                   "The student failed in January and registration for February is open.")


def passed_course(b: Builder):
    n = b.rng.randint(2, 5)
    b.enrolled_course(n, set(range(1, n + 1)))
    b.past_exam(b.rng.randint(6, 10), viewed=True)
    p = b.period("FEBRUARY", "Februarski rok", -DAY * b.rng.uniform(1, 3), DAY * b.rng.uniform(3, 7))
    b.exam(p, DAY * b.rng.uniform(10, 15))
    return b.build("passed_course", "structural", _label(None),
                   "The student already passed the course, so the next exam period is irrelevant.")


def registration_closing_vs_material(b: Builder):
    n = b.rng.randint(2, 4)
    b.enrolled_course(n, set(range(1, n + 1)))
    p = b.period("JANUARY", "Januarski rok", -DAY * b.rng.uniform(4, 6), b.rng.uniform(3, 20))
    e = b.exam(p, DAY * b.rng.uniform(8, 12))
    b.lesson(n + 1, -b.rng.uniform(2, 20))
    return b.build("registration_closing_vs_material", "content", _label("register_exam", e),
                   "Exam registration closes within a day; the new lesson can be downloaded later.")


def registration_far_vs_material(b: Builder):
    n = b.rng.randint(2, 4)
    b.enrolled_course(n, set(range(1, n + 1)))
    p = b.period("JANUARY", "Januarski rok", -DAY * b.rng.uniform(1, 2), DAY * b.rng.uniform(4, 7))
    b.exam(p, DAY * b.rng.uniform(10, 15))
    key = b.lesson(n + 1, -b.rng.uniform(2, 20))
    return b.build("registration_far_vs_material", "control", _label("download_material", key),
                   "Registration is open for several more days, so the new lesson comes first.")


# ---- relational: the answer follows from relations between items ----

def needed_lesson_through_prerequisite(b: Builder):
    n = b.rng.randint(5, 6)
    j = b.rng.randint(1, n - 4)      # skipped, unrelated to the assignment
    m = b.rng.randint(j + 1, n - 1)  # skipped, and lesson k builds on it
    k = b.rng.randint(m + 1, n)      # what the assignment text names; the student has it
    b.enrolled_course(n, set(range(1, n + 1)) - {j, m})
    b.builds_on(f"L{k}", f"L{m}")
    key = b.assignment(b.phrase("needs").format(n=k), due_h=b.rng.uniform(6, 20),
                       posted_h=-DAY * b.rng.uniform(3, 6))
    b.needs(key, f"L{k}")
    return b.build("needed_lesson_through_prerequisite", "relational", _label("download_material", f"L{m}"),
                   f"The urgent assignment needs lesson {k}, which the student has, but lesson {k} builds "
                   f"on lesson {m}, which the student skipped. Only the relations say so; the earlier "
                   f"skipped lesson {j} is not needed.")


def prerequisites_in_place(b: Builder):
    n = b.rng.randint(5, 6)
    j = b.rng.randint(1, n - 4)
    m = b.rng.randint(j + 1, n - 1)
    k = b.rng.randint(m + 1, n)
    b.enrolled_course(n, set(range(1, n + 1)) - {j})
    b.builds_on(f"L{k}", f"L{m}")
    key = b.assignment(b.phrase("needs").format(n=k), due_h=b.rng.uniform(6, 20),
                       posted_h=-DAY * b.rng.uniform(3, 6))
    b.needs(key, f"L{k}")
    return b.build("prerequisites_in_place", "relational", _label("submit_assignment", key),
                   f"The urgent assignment needs lesson {k} and, through it, lesson {m}; the student has "
                   f"both, so it can be submitted now. The skipped lesson {j} is unrelated.")


TEMPLATES = [
    not_enrolled, new_announcement, new_lesson_after_last, several_pending, skipped_lesson,
    open_assignment, new_grade, expired_assignment, idle,
    urgent_deadline_vs_material, urgent_deadline_vs_minor_announcement, corrected_lesson,
    assignment_needs_lesson,
    urgent_deadline_relevant_announcement, corrected_lesson_already_redownloaded,
    # added with the exam process; kept last so the earlier scenarios stay the same
    exam_registration_open, exam_result_posted, failed_exam_next_period, passed_course,
    registration_closing_vs_material, registration_far_vs_material,
    # added with the agent: answers that depend on relations between items
    needed_lesson_through_prerequisite, prerequisites_in_place,
]


def generate(split: str, per_template: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    out = []
    for template in TEMPLATES:
        for i in range(per_template):
            sc = template(Builder(rng, split))
            sc["id"] = f"{split}-{sc['template']}-{i + 1:02d}"
            sc["split"] = split
            out.append(sc)
    return out
