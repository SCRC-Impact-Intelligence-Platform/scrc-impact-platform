from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.department import Department, researcher_departments
from app.schemas.department import DepartmentResponse, DepartmentWrite

router = APIRouter(prefix="/departments", tags=["Departments"])


@router.get("", response_model=list[DepartmentResponse])
def list_departments(db: Session = Depends(get_db)):
    return db.scalars(select(Department).order_by(Department.name)).all()


@router.post("", response_model=DepartmentResponse, status_code=201)
def create_department(payload: DepartmentWrite, db: Session = Depends(get_db)):
    _check_unique(db, payload.name)
    department = Department(name=payload.name)
    db.add(department)
    _commit(db)
    db.refresh(department)
    return department


@router.patch("/{department_id}", response_model=DepartmentResponse)
def rename_department(department_id: int, payload: DepartmentWrite, db: Session = Depends(get_db)):
    department = _get(db, department_id)
    _check_unique(db, payload.name, department_id)
    department.name = payload.name
    _commit(db)
    db.refresh(department)
    return department


@router.delete("/{department_id}", status_code=204)
def delete_department(department_id: int, db: Session = Depends(get_db)):
    department = _get(db, department_id)
    members = db.scalar(
        select(func.count()).where(researcher_departments.c.department_id == department_id)
    )
    if members:
        people = "1 researcher" if members == 1 else f"{members} researchers"
        raise HTTPException(409, f"{department.name} still has {people}. Remove them from it first.")
    db.delete(department)
    db.commit()


def _get(db: Session, department_id: int) -> Department:
    department = db.get(Department, department_id)
    if department is None:
        raise HTTPException(404, "Department not found")
    return department


def _check_unique(db: Session, name: str, exclude_id: int | None = None) -> None:
    # Case-insensitive, so "Biology" and "biology" can't both exist (SQLite's unique index is case-sensitive).
    query = select(Department.id).where(func.lower(Department.name) == name.lower())
    if exclude_id is not None:
        query = query.where(Department.id != exclude_id)
    if db.scalar(query) is not None:
        raise HTTPException(409, "Department already exists")


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Department already exists")
