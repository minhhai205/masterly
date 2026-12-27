"""What the tutor is told to say in a turn. The system decides; the tutor puts it into words.

Written for the model, in English; it answers in the language of the path.
"""

from __future__ import annotations

from typing import Any

from .store import StudyConcept, StudyPart, StudyPath, StudyQuestion

_NEXT = (
    "The system puts a question on this concept right below your text, on a card of its own. "
    "Do not ask a question to be answered, do not announce one, and do not say what it will be about."
)


def _ideas(concept: StudyConcept, numbers: list[int] | None = None) -> str:
    texts = concept.idea_texts
    wanted = numbers or range(1, len(texts) + 1)
    return "\n".join(f"- {texts[n - 1]}" for n in wanted if 0 < n <= len(texts))


def _asked(question: StudyQuestion) -> str:
    lines = [f"Question: {question.prompt}"]
    if question.options:
        lines += [f"  - {option['text']}" for option in question.options]
    if question.status == "done":
        said = question.response if question.response is not None else "(said they do not know)"
        lines += [
            f"The learner's answer: {said}",
            f"Right answer: {question.answer}",
            f"Why: {question.explanation}",
        ]
        for item in question.detail.get("ideas") or []:
            wrong = f" ({item['misconception']})" if item.get("misconception") else ""
            lines.append(f"  - {item['verdict']}: {item['text']}{wrong}")
        lines += [f"Misconception shown: {text}" for text in question.misconceptions]
    return "\n".join(lines)


def teach(concept: StudyConcept, objective: str) -> str:
    return (
        f'Teach the concept "{concept.name}" to someone meeting it for the first time.\n'
        + (f"The part it belongs to leads to: {objective}\n" if objective else "")
        + f"What they must grasp, all of it:\n{_ideas(concept)}\n\n"
        "Keep it short: begin with what it is or what it is for, take the ideas in an order in which "
        "each makes the next easier, and give one concrete example worked through. Teach from the "
        "sources and name the page in brackets where a statement comes from one. Where the sources "
        "are too thin to understand an idea from, explain it further and say plainly that this part "
        "is not in the documents. " + _NEXT
    )


def reteach(concept: StudyConcept, objective: str, last: StudyQuestion | None) -> str:
    return (
        f'The learner does not have "{concept.name}" yet or has forgotten it. Teach it again, in '
        "another way than before: simpler words, another example, smaller steps.\n"
        + (f"The part it belongs to leads to: {objective}\n" if objective else "")
        + f"What they must grasp:\n{_ideas(concept)}\n"
        + (f"\nWhat was just asked:\n{_asked(last)}\n" if last else "")
        + "\nBe plain and encouraging, without praise for what was not done. " + _NEXT
    )


def explain(concept: StudyConcept, last: StudyQuestion | None) -> str:
    if last is None:
        return reteach(concept, "", None)
    return (
        f'The learner answered a question on "{concept.name}" and it was not right, or not complete. '
        "The card already shows the verdict, the right answer and its explanation; do not repeat them.\n"
        f"{_asked(last)}\n\n"
        "Speak to exactly what went wrong: say what in their thinking does not hold and why, or what "
        "is missing and why it matters, with a small example or counter-example of your own. Leave "
        "alone what they had right, apart from a word saying so. A few sentences are enough. " + _NEXT
    )


def probe(concept: StudyConcept, base: StudyConcept, reason: str) -> str:
    return (
        f'The learner has been wrong twice on "{concept.name}". It builds on "{base.name}"'
        + (f" ({reason})" if reason else "")
        + ". In one or two sentences say that you will first look at that, and why it may be what is "
        "in the way. Do not teach it yet. " + _NEXT
    )


def remedial(
    concept: StudyConcept, base: StudyConcept, reason: str, question: StudyQuestion | None
) -> str:
    return (
        f'"{base.name}", which "{concept.name}" builds on, turned out not to be solid.\n'
        + (f"{_asked(question)}\n\n" if question else "")
        + f"Go over it briefly:\n{_ideas(base)}\n"
        f'Keep to what "{concept.name}" needs of it' + (f": {reason}" if reason else "") + ". " + _NEXT
    )


def back_from_base(concept: StudyConcept, base: StudyConcept, right: bool) -> str:
    return (
        f'You looked at "{base.name}" first; the learner '
        + ("has that. " if right else "is still unsure of it, and can come back to it later. ")
        + f'Now you return to "{concept.name}": say so in a few words and tie the two together.'
    )


def passed(concept: StudyConcept) -> str:
    return f'The learner has just shown that they have "{concept.name}". Say so in half a sentence, then go on.'


def set_aside(concept: StudyConcept, last: StudyQuestion) -> str:
    return (
        f'The learner has been helped with "{concept.name}" several times and it is still not there. '
        f"The system now leaves it for later.\n{_asked(last)}\n\n"
        "Give them the full solution to this last question, step by step. Then say that the concept is "
        "put aside for now, that this is not held against them, and that they can come back to it any "
        "time from the outline. Ask nothing."
    )


def left_for_later(concept: StudyConcept) -> str:
    return f'The learner chose to leave "{concept.name}" for later. Acknowledge it in a few words.'


def part_left_for_later(part: StudyPart) -> str:
    return f'The learner chose to leave the part "{part.name}" for later. Acknowledge it in a few words.'


def hint(question: StudyQuestion) -> str:
    return (
        f"The learner asks for a hint on the open question.\nQuestion: {question.prompt}\n"
        + "".join(f"  - {option['text']}\n" for option in question.options)
        + "Give one hint: point to the idea to use, or to the first step, or ask them something that "
        "gets them going. Never state the answer, never say which options are wrong, and do not "
        "confirm a guess. Two or three sentences."
    )


def unclear(question: StudyQuestion, ideas: list[dict[str, Any]]) -> str:
    said = "\n".join(f"- {item.get('said') or question.response}" for item in ideas)
    return (
        f"The learner's answer can be read in two ways, so it is not graded yet.\nQuestion: "
        f"{question.prompt}\nTheir answer: {question.response}\nWhat is not clear:\n{said}\n"
        "Ask them, in one or two sentences, what they mean by that. Do not say what would be right, "
        "and do not hint that it is wrong. They write their addition on the question's card below."
    )


def void(question: StudyQuestion, why: str) -> str:
    return (
        "The question they just answered turned out to be faulty, so it does not count.\n"
        f"Question: {question.prompt}\nExpected answer: {question.answer}\n"
        + (f"What is wrong with it: {why}\n" if why else "")
        + "Begin by saying so in one or two sentences, with what is wrong, and that it does not count."
    )


def kept(question: StudyQuestion, complaint: str) -> str:
    return (
        "The learner says a question is wrong. It was looked at again and holds.\n"
        + (f"{_asked(question)}\n" if question.status == "done" else f"Question: {question.prompt}\n")
        + (f"What they say: {complaint}\n" if complaint else "")
        + "Explain why it holds, taking what they say seriously and going by the sources."
        + (
            " The question is still open: do not give away its answer."
            if question.status == "waiting"
            else ""
        )
    )


def regraded(question: StudyQuestion, changed: bool) -> str:
    return (
        "The learner asked for their answer to be graded again. "
        + (
            f"The result changed to: {question.result}. Say so and what made the difference."
            if changed
            else "The result stays. Say so kindly, and name what is still missing in their words."
        )
        + f"\n{_asked(question)}"
    )


def talk(question: StudyQuestion | None, last: StudyQuestion | None = None) -> str:
    return (
        "The learner has written to you. Answer what they ask, from the sources first; search the "
        "path's documents when these are not enough, and say when something is not in the documents."
        + (f"\nThe question they answered last, in case they ask about it:\n{_asked(last)}" if last else "")
        + (
            f"\nA question is open on its card:\n{question.prompt}\n"
            "You may help them think, but never give away its answer nor confirm a guess. When their "
            "message is an answer to it, tell them to send it from the card."
            if question
            else " Do not set them a question to answer: the system does that when they go on."
        )
    )


def part_done(part: StudyPart, following: StudyPart, owed: list[StudyConcept]) -> str:
    return (
        f'The learner has finished the part "{part.name}": every concept was shown again in the last '
        "questions.\nConcepts: " + ", ".join(c.name for c in part.concepts if c not in owed) + "\n"
        + ("Left for later: " + ", ".join(c.name for c in owed) + "\n" if owed else "")
        + f'Next part: "{following.name}": {following.objective}\n'
        "Congratulate them in one sentence, sum up in two or three lines how these concepts hang "
        "together, and say what comes next. Do not start teaching it and ask nothing."
    )


def path_done(path: StudyPath, owed: list[StudyConcept], left: list[StudyPart]) -> str:
    waiting = [f'the part "{part.name}"' for part in left]
    waiting += [c.name for c in owed if c.part_id not in {part.id for part in left}]
    return (
        f'The learner has reached the end of the path "{path.name}", whose goal was: {path.goal}\n'
        "Parts: " + "; ".join(part.name for part in path.parts) + "\n"
        + ("Still left for later: " + ", ".join(waiting) + "\n" if waiting else "")
        + "Say so, sum up what they can do now, and say that reviews will come back to what they "
        "learned so that it lasts."
        + (" Suggest going back to what was left, from the outline." if waiting else "")
        + " Ask nothing."
    )


def review_done(names: dict[str, list[str]]) -> str:
    lines = [
        f"{label}: {', '.join(names[rating])}"
        for rating, label in (
            ("good", "Remembered"),
            ("hard", "Remembered with effort"),
            ("again", "Forgotten and gone over again"),
        )
        if names.get(rating)
    ]
    return (
        "The review is over.\n" + "\n".join(lines) + "\n"
        "Sum it up in two or three sentences: what held, what to keep an eye on. The system sets the "
        "next dates by itself. Ask nothing and teach nothing new."
    )


def nothing_to_review() -> str:
    return "There was nothing to review. Say so in half a sentence, then go on."
