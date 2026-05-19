from sqlalchemy.ext.declarative import as_declarative, declared_attr
from sqlalchemy.orm import class_mapper
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Column, Integer, String, Boolean, DateTime, Time, Float, Text, ForeignKey, JSON, Numeric, Date, \
    TIMESTAMP, UUID, LargeBinary, text as text_sql, Interval
from sqlalchemy.types import Enum
from sqlalchemy.ext.declarative import declarative_base


@as_declarative()
class Base:
    id: int
    __name__: str

    # Auto-generate table name if not provided
    @declared_attr
    def __tablename__(cls):
        return cls.__name__.lower()

    # Generic to_dict() method
    def to_dict(self):
        """
        Converts the SQLAlchemy model instance to a dictionary, ensuring UUID fields are converted to strings.
        """
        result = {}
        for column in class_mapper(self.__class__).columns:
            value = getattr(self, column.key)
                # Handle UUID fields
            if isinstance(value, uuid.UUID):
                value = str(value)
            # Handle datetime fields
            elif isinstance(value, datetime):
                value = value.isoformat()  # Convert to ISO 8601 string
            # Handle Decimal fields
            elif isinstance(value, Decimal):
                value = float(value)

            result[column.key] = value
        return result




class Assignments(Base):
    __tablename__ = "assignments"

    id = Column(UUID, primary_key=True, server_default=text_sql("gen_random_uuid()"))
    course_id = Column(UUID, nullable=True)
    title = Column(String, nullable=True)
    description = Column(String, nullable=True)
    due_date = Column(Time, nullable=True, server_default=text_sql("now()"))
    total_marks = Column(Integer, nullable=True)
    created_at = Column(Time, nullable=True, server_default=text_sql("now()"))


class Courses(Base):
    __tablename__ = "courses"

    id = Column(UUID, primary_key=True, server_default=text_sql("gen_random_uuid()"))
    title = Column(String, nullable=True)
    description = Column(String, nullable=True)
    teacher_id = Column(UUID, nullable=True)
    created_at = Column(Time, nullable=True, server_default=text_sql("now()"))


class Enrollments(Base):
    __tablename__ = "enrollments"

    id = Column(UUID, primary_key=True, server_default=text_sql("gen_random_uuid()"))
    student_id = Column(UUID, nullable=True)
    course_id = Column(UUID, nullable=True)
    enrolled_at = Column(Time, nullable=True, server_default=text_sql("now()"))


class Grades(Base):
    __tablename__ = "grades"

    id = Column(UUID, primary_key=True, server_default=text_sql("gen_random_uuid()"))
    submission_id = Column(UUID, nullable=True)
    marks = Column(Integer, nullable=True)
    feedback = Column(String, nullable=True)
    graded_by = Column(UUID, nullable=True)
    graded_at = Column(Time, nullable=True, server_default=text_sql("now()"))


class MaysonPlatformAuth(Base):
    __tablename__ = "mayson_platform_auth"

    id = Column(Integer, primary_key=True, autoincrement=True)
    mobile = Column(String, nullable=True)
    password = Column(String, nullable=True)
    is_verified = Column(String, nullable=True)
    created_at = Column(Time, nullable=True, server_default=text_sql("now()"))


class Submissions(Base):
    __tablename__ = "submissions"

    id = Column(UUID, primary_key=True, server_default=text_sql("gen_random_uuid()"))
    assignment_id = Column(UUID, nullable=True)
    student_id = Column(UUID, nullable=True)
    submitted_code = Column(String, nullable=True)
    file_url = Column(String, nullable=True)
    submitted_at = Column(Time, nullable=True, server_default=text_sql("now()"))
    status = Column(String, nullable=True)


class Users(Base):
    __tablename__ = "users"

    id = Column(UUID, primary_key=True, server_default=text_sql("gen_random_uuid()"))
    full_name = Column(String, nullable=True)
    email = Column(String)
    password_hash = Column(String)
    role = Column(String, nullable=True)
    created_at = Column(Time, nullable=True, server_default=text_sql("now()"))


