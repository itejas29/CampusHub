"""Shared policy for student profiles and the generic student directory."""
from sqlalchemy import false, or_, select, true
from app.core.modules import module_enabled
from app.models.enums import CoordinationDomain, Role
from app.models.identity import Faculty, Student, User
from app.models.engagement import MentorAssignment
from app.models.internships import InternshipEnrollment, InternshipProgram
from app.services import scope

def visibility(db, viewer: User, student: Student) -> set[str]:
    """Which sections this viewer may see. Empty means no access at all.

    Returned as a set rather than a boolean because the sections genuinely
    differ: a mentor sees meetings the coordinator does not, and a coordinator
    sees evaluation marks a peer mentor of another module does not.
    """
    everything = {"personal", "academic", "internship", "documents",
                  "evaluation", "mentor"}

    if viewer.has_role(Role.SUPER_ADMIN):
        return everything
    if student.user_id == viewer.id:
        return everything

    faculty = db.scalar(select(Faculty).where(Faculty.user_id == viewer.id))
    if faculty is None:
        return set()

    # The department head oversees every student, even when coordinators
    # already hold the individual module seats. Appointments do not remove
    # the head's read access.
    department = scope.hod_department(db, viewer)
    if viewer.has_role(Role.HOD) and department and department.id == student.department_id:
        return everything

    granted: set[str] = set()

    # A department administrator over the student's own department.
    if (viewer.has_role(Role.DEPARTMENT_ADMIN)
            and faculty.department_id == student.department_id):
        granted |= everything

    # The student's assigned mentor.
    mentored = db.scalar(select(MentorAssignment).where(
        MentorAssignment.student_id == student.id,
        MentorAssignment.faculty_id == faculty.id,
        MentorAssignment.is_active.is_(True)))
    if mentored:
        granted |= everything

    # A coordinator of a module this student actually participates in. Note the
    # scope is checked per programme: coordinating Summer Internship for ICT
    # grants nothing over CSSI, and nothing over another department.
    enrollments = db.scalars(select(InternshipEnrollment).where(
        InternshipEnrollment.student_id == student.id))
    for enrollment in enrollments:
        program = db.get(InternshipProgram, enrollment.program_id)
        if program is None:
            continue
        if scope.can_manage_program(db, viewer, program):
            granted |= {"personal", "academic", "internship", "documents",
                        "evaluation"}

    # Elective and MOOC coordinators see the academic side within their scope.
    for domain in (CoordinationDomain.OPEN_ELECTIVE, CoordinationDomain.CORE_ELECTIVE,
                   CoordinationDomain.MOOC, CoordinationDomain.MINOR):
        if module_enabled(domain) and scope.coordinates(db, viewer, domain, student.department_id):
            granted |= {"personal", "academic"}

    # Being a mentor for a module in a department is NOT a reason to open every
    # student in it. Mentor access is earned per student: either a mentorship
    # assignment (checked above) or being the mentor recorded on one of this
    # student's own internship enrolments.
    mentored_enrollment = db.scalar(select(InternshipEnrollment).where(
        InternshipEnrollment.student_id == student.id,
        InternshipEnrollment.mentor_faculty_id == faculty.id))
    if mentored_enrollment is not None:
        granted |= {"personal", "internship", "documents", "evaluation"}

    return granted


def directory_filter(db, viewer: User):
    """Directory rows are department-scoped, with explicit mentor exceptions."""
    if viewer.has_role(Role.SUPER_ADMIN):
        return true()
    if viewer.has_role(Role.HOD):
        department = scope.hod_department(db, viewer)
        return Student.department_id == department.id if department else false()
    faculty = db.scalar(select(Faculty).where(Faculty.user_id == viewer.id))
    if faculty is None:
        return false()
    return or_(
        Student.department_id == faculty.department_id if faculty.department_id is not None else false(),
        Student.id.in_(select(MentorAssignment.student_id).where(
            MentorAssignment.faculty_id == faculty.id, MentorAssignment.is_active.is_(True))),
        Student.id.in_(select(InternshipEnrollment.student_id).where(
            InternshipEnrollment.mentor_faculty_id == faculty.id)),
    )
