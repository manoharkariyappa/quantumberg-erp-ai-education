"""Cohort summaries derived only from approved native evaluations."""

import json
from collections import Counter, defaultdict


def analyze_results(results, subject=None, class_name=None):
    topic_student_scores = defaultdict(lambda: defaultdict(list))
    incorrect_questions = Counter()
    misconceptions = Counter()
    students_needing_support = []
    valid_students = set()
    valid_evaluations = 0
    valid_percentages = []
    valid_marks = []

    for row in results:
        if row.get("custom_ai_evaluation_status") != "Approved" or not row.get("custom_ai_evaluation_details"):
            continue
        try:
            details = json.loads(row.custom_ai_evaluation_details or "{}")
        except (TypeError, ValueError):
            continue
        questions = details.get("questions")
        if not isinstance(questions, list):
            continue
        valid_evaluations += 1
        student = row.get("student")
        if student:
            valid_students.add(student)
        percentage = float(row.get("custom_ai_percentage") or 0)
        valid_percentages.append(percentage)
        valid_marks.append(float(row.get("custom_ai_marks") or 0))
        if percentage < 50:
            students_needing_support.append({
                "student": student,
                "student_name": row.get("student_name"),
                "percentage": percentage,
            })
        for item in questions:
            if not isinstance(item, dict):
                continue
            maximum = float(item.get("maximum_marks") or 0)
            if maximum <= 0:
                continue
            fraction = float(item.get("awarded_marks") or 0) / maximum
            for evidence in item.get("syllabus_sources") or []:
                topic = str(evidence.get("topic") or evidence.get("chapter") or "Uncategorized").strip()
                topic_student_scores[topic][student or str(row.get("name") or id(row))].append(fraction)
            if fraction < 0.5:
                incorrect_questions[str(item.get("question_number"))] += 1
            for misconception in item.get("misconceptions") or []:
                description = str(misconception).strip()[:240]
                if description:
                    misconceptions[description] += 1

    weak_topics = []
    for topic, by_student in topic_student_scores.items():
        student_scores = [sum(scores) / len(scores) for scores in by_student.values() if scores]
        if student_scores and sum(student_scores) / len(student_scores) < 0.6:
            weak_topics.append({
                "topic": topic,
                "students_struggling": sum(score < 0.6 for score in student_scores),
                "average_score_percentage": round(sum(student_scores) / len(student_scores) * 100, 1),
                "recommendation": f"Review {topic} and provide targeted practice.",
            })
    return {
        "class": class_name,
        "subject": subject,
        "total_students": len(valid_students),
        "completed_evaluations": valid_evaluations,
        "average_class_marks": round(sum(valid_marks) / len(valid_marks), 2) if valid_marks else None,
        "average_class_percentage": round(sum(valid_percentages) / len(valid_percentages), 2) if valid_percentages else None,
        "weak_topics": sorted(weak_topics, key=lambda item: item["average_score_percentage"]),
        "commonly_incorrect_questions": [
            {"question_number": number, "students": count}
            for number, count in incorrect_questions.most_common()
        ],
        "common_misconceptions": [
            {"description": description, "count": count}
            for description, count in misconceptions.most_common(10)
        ],
        "students_needing_support": students_needing_support,
    }
