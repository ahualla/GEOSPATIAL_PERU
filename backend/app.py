import os
import io
import uuid
import smtplib
from email.message import EmailMessage
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, get_jwt_identity, jwt_required
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import func, inspect, text
import boto3
from botocore.exceptions import BotoCoreError, ClientError

app = Flask(__name__)
database_url = os.getenv("DATABASE_URL", "sqlite:///geospatial_peru.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
elif database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
app.config.update(
    SQLALCHEMY_DATABASE_URI=database_url,
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True, "pool_recycle": 300},
    JWT_SECRET_KEY=os.getenv("JWT_SECRET_KEY", ""),
    JWT_ACCESS_TOKEN_EXPIRES=timedelta(hours=12),
)
if not app.config["JWT_SECRET_KEY"]:
    raise RuntimeError("Configura JWT_SECRET_KEY como variable de entorno segura.")
db = SQLAlchemy(app)
jwt = JWTManager(app)
CORS(app, resources={r"/api/*": {"origins": os.getenv("CORS_ORIGINS", "*").split(",")}})

def utcnow():
    return datetime.now(timezone.utc)

def as_utc(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)

def notify_admin_course_passed(student, course, enrollment, final_grade, best_exam):
    host=os.getenv("SMTP_HOST","").strip()
    if not host:
        app.logger.warning("Notificación por correo omitida: configura SMTP_HOST/SMTP_USER/SMTP_PASSWORD en Render.")
        return False
    message=EmailMessage()
    message["Subject"]="GEOSPATIAL_PERU | Curso aprobado: "+course.title
    message["From"]=os.getenv("SMTP_FROM",os.getenv("SMTP_USER",""))
    message["To"]=os.getenv("ADMIN_NOTIFICATION_EMAIL","proyectos.ing.ambientales@gmail.com")
    message.set_content(
        "Un estudiante aprobó un curso en GEOSPATIAL_PERU.\n\n"
        "Estudiante: "+student.name+"\nCorreo: "+student.email+"\n"
        "Curso: "+course.title+"\nMatrícula: "+str(enrollment.id)+"\n"
        "Mejor nota del examen final: "+str(best_exam)+"/20\n"
        "Nota final ponderada: "+str(final_grade)+"/20\n"
        "El certificado queda programado para estar disponible cinco días calendario después de la aprobación."
    )
    try:
        port=int(os.getenv("SMTP_PORT","587"))
        with smtplib.SMTP(host,port,timeout=20) as server:
            server.starttls()
            server.login(os.getenv("SMTP_USER",""),os.getenv("SMTP_PASSWORD",""))
            server.send_message(message)
        return True
    except Exception:
        app.logger.exception("No se pudo enviar el aviso de aprobación por correo.")
        return False

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(140), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default="student", nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

class Course(db.Model):
    id = db.Column(db.String(80), primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text, default="")
    price_pen = db.Column(db.Numeric(10, 2), default=0)
    duration = db.Column(db.String(80), default="")
    active = db.Column(db.Boolean, default=True)

class Enrollment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    course_id = db.Column(db.String(80), db.ForeignKey("course.id"), nullable=False)
    status = db.Column(db.String(24), default="pending_payment", nullable=False)
    payment_reference = db.Column(db.String(180))
    payment_notes = db.Column(db.Text)
    enrolled_at = db.Column(db.DateTime(timezone=True), default=utcnow)
    approved_at = db.Column(db.DateTime(timezone=True))
    __table_args__ = (db.UniqueConstraint("user_id", "course_id", name="uq_user_course"),)

class Lesson(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.String(80), db.ForeignKey("course.id"), nullable=False)
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text, default="")
    content_url = db.Column(db.Text, default="")
    youtube_url = db.Column(db.Text, default="")
    drive_url = db.Column(db.Text, default="")
    position = db.Column(db.Integer, default=1)
    published = db.Column(db.Boolean, default=False)

class ExamQuestion(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.String(80), db.ForeignKey("course.id"), nullable=False)
    lesson_id = db.Column(db.Integer, db.ForeignKey("lesson.id"), nullable=True, index=True)
    exam_type = db.Column(db.String(16), default="final", nullable=False, index=True)
    question_type = db.Column(db.String(40), default="multiple_choice")
    prompt = db.Column(db.Text, nullable=False)
    options_json = db.Column(db.JSON, nullable=False)
    correct_option = db.Column(db.Integer, nullable=False)
    explanation = db.Column(db.Text, default="")
    media_url = db.Column(db.Text, default="")
    media_type = db.Column(db.String(40), default="")
    options_media_json = db.Column(db.JSON, default=list)
    position = db.Column(db.Integer, default=1)
    published = db.Column(db.Boolean, default=True)

class ExamAttempt(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    enrollment_id = db.Column(db.Integer, db.ForeignKey("enrollment.id"), nullable=False)
    lesson_id = db.Column(db.Integer, db.ForeignKey("lesson.id"), nullable=True, index=True)
    attempt_type = db.Column(db.String(16), default="final", nullable=False, index=True)
    score = db.Column(db.Numeric(5, 2), nullable=False)
    passed = db.Column(db.Boolean, nullable=False)
    answers_json = db.Column(db.JSON, nullable=False)
    attempted_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

class Certificate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    enrollment_id = db.Column(db.Integer, db.ForeignKey("enrollment.id"), unique=True, nullable=False)
    verification_code = db.Column(db.String(40), unique=True, nullable=False, default=lambda: uuid.uuid4().hex[:16].upper())
    eligible_at = db.Column(db.DateTime(timezone=True), nullable=False)
    issued_at = db.Column(db.DateTime(timezone=True))

def user_payload(user):
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role}

def current_user():
    return db.session.get(User, int(get_jwt_identity()))

def admin_required(fn):
    @wraps(fn)
    @jwt_required()
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user or user.role != "admin":
            return jsonify(error="Acceso exclusivo de administración."), 403
        return fn(*args, **kwargs)
    return wrapper

def enrollment_for(user_id, course_id):
    return Enrollment.query.filter_by(user_id=user_id, course_id=course_id).first()

@app.get("/")
def health():
    return jsonify(service="GEOSPATIAL_PERU Aula Virtual API", status="ok")

@app.get("/api/health")
def api_health():
    return jsonify(status="ok", service="geospatial-peru-aula")

@app.post("/api/auth/register")
def register():
    return jsonify(error="El registro público está deshabilitado. Solicita tus credenciales por WhatsApp al +51 942 827 023."), 403

@app.post("/api/auth/login")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    user = User.query.filter(func.lower(User.email) == email).first()
    if not user or not check_password_hash(user.password_hash, data.get("password") or ""):
        return jsonify(error="Correo o contraseña incorrectos."), 401
    return jsonify(access_token=create_access_token(identity=str(user.id)), user=user_payload(user))

@app.get("/api/auth/me")
@jwt_required()
def me():
    user = current_user()
    return jsonify(user=user_payload(user)) if user else (jsonify(error="Cuenta no encontrada."), 404)

@app.get("/api/courses")
def courses():
    rows = Course.query.filter_by(active=True).order_by(Course.title).all()
    return jsonify(courses=[{"id": c.id, "title": c.title, "description": c.description, "price_pen": float(c.price_pen or 0), "duration": c.duration} for c in rows])

@app.post("/api/enrollments")
@jwt_required()
def create_enrollment():
    user = current_user()
    data = request.get_json(silent=True) or {}
    course_id = data.get("course_id")
    course = db.session.get(Course, course_id)
    if not course or not course.active:
        return jsonify(error="Curso no disponible."), 404
    existing = enrollment_for(user.id, course_id)
    if existing:
        return jsonify(error="Ya tienes una matrícula para este curso.", enrollment_id=existing.id, status=existing.status), 409
    is_free = float(course.price_pen or 0) <= 0
    enrollment = Enrollment(
        user_id=user.id, course_id=course_id,
        status="approved" if is_free else "pending_payment",
        approved_at=utcnow() if is_free else None,
        payment_reference=(data.get("payment_reference") or "")[:180],
        payment_notes=(data.get("payment_notes") or "")[:2000]
    )
    db.session.add(enrollment)
    db.session.commit()
    message = "Matrícula gratuita confirmada. Ya puedes ingresar al aula." if is_free else "Solicitud registrada. Tu acceso se habilitará cuando se valide el pago."
    return jsonify(message=message, enrollment_id=enrollment.id, status=enrollment.status), 201

@app.get("/api/my/enrollments")
@jwt_required()
def my_enrollments():
    user = current_user()
    rows = Enrollment.query.filter_by(user_id=user.id).order_by(Enrollment.enrolled_at.desc()).all()
    output = []
    for e in rows:
        c = db.session.get(Course, e.course_id)
        latest = ExamAttempt.query.filter_by(enrollment_id=e.id).order_by(ExamAttempt.attempted_at.desc()).first()
        cert = Certificate.query.filter_by(enrollment_id=e.id).first()
        class_avg, class_required, class_done = _class_grade(e)
        best_final, final_attempts = _best_final(e)
        weighted_grade = round(0.75 * (class_avg if class_avg is not None else 0) + 0.25 * best_final, 2) if class_avg is not None and best_final is not None else None
        output.append({
            "id": e.id, "course_id": e.course_id, "course_title": c.title if c else e.course_id,
            "status": e.status, "approved_at": e.approved_at.isoformat() if e.approved_at else None,
            "latest_score": float(latest.score) if latest else None, "passed": latest.passed if latest else False,
            "class_average": class_avg, "class_quizzes_required": class_required, "class_quizzes_completed": class_done,
            "best_final_score": best_final, "final_attempts_used": final_attempts, "final_grade": weighted_grade,
            "retake_authorized": e.status == "retake_authorized",
            "certificate_available": bool(cert and as_utc(cert.eligible_at) <= utcnow()),
            "certificate_eligible_at": cert.eligible_at.isoformat() if cert else None
        })
    return jsonify(enrollments=output)

@app.get("/api/enrollments/<int:enrollment_id>/lessons")
@jwt_required()
def lessons(enrollment_id):
    user = current_user()
    enrollment = db.session.get(Enrollment, enrollment_id)
    if not enrollment or enrollment.user_id != user.id:
        return jsonify(error="Matrícula no encontrada."), 404
    if enrollment.status not in ("approved", "retake_authorized", "completed"):
        return jsonify(error="El acceso al aula está pendiente de validación."), 403
    rows = Lesson.query.filter_by(course_id=enrollment.course_id, published=True).order_by(Lesson.position).all()
    output = []
    for lesson in rows:
        url = lesson.content_url or ""
        if url.startswith("s3://"):
            bucket, key = url[5:].split("/", 1)
            client = boto3.client("s3", endpoint_url=os.getenv("AWS_ENDPOINT_URL_S3"), region_name=os.getenv("AWS_REGION", "us-east-1"), aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"), aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"))
            url = client.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": key}, ExpiresIn=600)
        has_quiz = ExamQuestion.query.filter_by(course_id=enrollment.course_id, lesson_id=lesson.id, exam_type="class", published=True).count() > 0
        output.append({"id": lesson.id, "title": lesson.title, "description": lesson.description, "content_url": url, "youtube_url": lesson.youtube_url or "", "drive_url": lesson.drive_url or "", "position": lesson.position, "has_quiz": has_quiz})
    return jsonify(lessons=output)

def _student_question_payload(q):
    media=q.media_url or ""
    if media.startswith("s3://"):
        bucket,key=media[5:].split("/",1)
        client=boto3.client("s3",endpoint_url=os.getenv("AWS_ENDPOINT_URL_S3"),region_name=os.getenv("AWS_REGION","us-east-1"),aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"))
        media=client.generate_presigned_url("get_object",Params={"Bucket":bucket,"Key":key},ExpiresIn=600)
    option_media=[]
    for item in (q.options_media_json or []):
        item=dict(item) if isinstance(item,dict) else {"url":str(item),"type":""}
        url=item.get("url","")
        if url.startswith("s3://"):
            b,k=url[5:].split("/",1)
            client=boto3.client("s3",endpoint_url=os.getenv("AWS_ENDPOINT_URL_S3"),region_name=os.getenv("AWS_REGION","us-east-1"),aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"))
            url=client.generate_presigned_url("get_object",Params={"Bucket":b,"Key":k},ExpiresIn=600)
        option_media.append({"url":url,"type":item.get("type","")})
    return {"id":q.id,"question_type":q.question_type or "multiple_choice","prompt":q.prompt,"options":q.options_json,"media_url":media,"media_type":q.media_type or "","options_media":option_media}

def _class_grade(enrollment):
    lessons=Lesson.query.filter_by(course_id=enrollment.course_id,published=True).all()
    ids=[x.id for x in lessons if ExamQuestion.query.filter_by(course_id=enrollment.course_id,lesson_id=x.id,exam_type="class",published=True).count()]
    attempts=ExamAttempt.query.filter_by(enrollment_id=enrollment.id,attempt_type="class").all()
    scores={a.lesson_id:float(a.score) for a in attempts}
    completed=sum(1 for x in ids if x in scores)
    if completed<len(ids): return None,len(ids),completed
    return (round(sum(scores[x] for x in ids)/len(ids),2) if ids else 20.0),len(ids),completed

def _best_final(enrollment):
    rows=ExamAttempt.query.filter_by(enrollment_id=enrollment.id,attempt_type="final").all()
    return max((float(x.score) for x in rows),default=None),len(rows)

@app.get("/api/enrollments/<int:enrollment_id>/lessons/<int:lesson_id>/quiz")
@jwt_required()
def class_quiz(enrollment_id,lesson_id):
    user=current_user(); enrollment=db.session.get(Enrollment,enrollment_id); lesson=db.session.get(Lesson,lesson_id)
    if not enrollment or enrollment.user_id!=user.id or not lesson or lesson.course_id!=enrollment.course_id: return jsonify(error="Matrícula o clase no encontrada."),404
    if enrollment.status not in ("approved","retake_authorized","failed"): return jsonify(error="Acceso al aula pendiente de validación."),403
    qs=ExamQuestion.query.filter_by(course_id=enrollment.course_id,lesson_id=lesson_id,exam_type="class",published=True).order_by(ExamQuestion.position,ExamQuestion.id).all()
    attempt=ExamAttempt.query.filter_by(enrollment_id=enrollment.id,lesson_id=lesson_id,attempt_type="class").first()
    return jsonify(attempted=bool(attempt),score=float(attempt.score) if attempt else None,questions=[_student_question_payload(q) for q in qs])

@app.post("/api/enrollments/<int:enrollment_id>/lessons/<int:lesson_id>/quiz/submit")
@jwt_required()
def submit_class_quiz(enrollment_id,lesson_id):
    user=current_user(); enrollment=db.session.get(Enrollment, enrollment_id); lesson=db.session.get(Lesson,lesson_id)
    if not enrollment or enrollment.user_id!=user.id or not lesson or lesson.course_id!=enrollment.course_id: return jsonify(error="Matrícula o clase no encontrada."),404
    if enrollment.status not in ("approved","retake_authorized","failed"): return jsonify(error="Acceso al aula pendiente de validación."),403
    if ExamAttempt.query.filter_by(enrollment_id=enrollment.id,lesson_id=lesson_id,attempt_type="class").first(): return jsonify(error="Este cuestionario ya fue enviado. Puedes continuar.",attempted=True),409
    qs=ExamQuestion.query.filter_by(course_id=enrollment.course_id,lesson_id=lesson_id,exam_type="class",published=True).all()
    if not qs: return jsonify(error="Esta clase no tiene cuestionario publicado."),409
    answers=(request.get_json(silent=True) or {}).get("answers") or {}
    score=round(sum(1 for q in qs if str(answers.get(str(q.id)))==str(q.correct_option))/len(qs)*20,2)
    db.session.add(ExamAttempt(enrollment_id=enrollment.id,lesson_id=lesson_id,attempt_type="class",score=score,passed=score>=13,answers_json=answers)); db.session.commit()
    avg,total,done=_class_grade(enrollment)
    return jsonify(score=score,passed=score>=13,class_average=avg,required_class_quizzes=total,completed_class_quizzes=done,message=("Cuestionario registrado. Puedes continuar." if score>=13 else "Desaprobaste este cuestionario, pero puedes continuar con la siguiente clase."))

@app.get("/api/enrollments/<int:enrollment_id>/exam")
@jwt_required()
def exam(enrollment_id):
    user=current_user(); enrollment=db.session.get(Enrollment,enrollment_id)
    if not enrollment or enrollment.user_id!=user.id: return jsonify(error="Matrícula no encontrada."),404
    if enrollment.status not in ("approved","retake_authorized","failed"): return jsonify(error="No tienes autorización para rendir el examen."),403
    avg,total,done=_class_grade(enrollment)
    if done<total: return jsonify(error="Debes enviar todos los cuestionarios de clase antes del examen. No necesitas aprobarlos.",required_class_quizzes=total,completed_class_quizzes=done),409
    qs=ExamQuestion.query.filter_by(course_id=enrollment.course_id,exam_type="final",published=True).filter(ExamQuestion.lesson_id.is_(None)).order_by(ExamQuestion.position,ExamQuestion.id).all()
    best,used=_best_final(enrollment); limit=3 if enrollment.status=="retake_authorized" and used>=2 else 2
    return jsonify(questions=[_student_question_payload(q) for q in qs],attempts_used=used,attempts_remaining=max(0,limit-used),best_final_score=best,class_average=avg,class_weight=75,final_weight=25)

@app.post("/api/enrollments/<int:enrollment_id>/exam/submit")
@jwt_required()
def submit_exam(enrollment_id):
    user=current_user(); enrollment=db.session.get(Enrollment,enrollment_id)
    if not enrollment or enrollment.user_id!=user.id: return jsonify(error="Matrícula no encontrada."),404
    if enrollment.status not in ("approved","retake_authorized","failed"): return jsonify(error="No tienes autorización para rendir el examen."),403
    avg,total,done=_class_grade(enrollment)
    if done<total: return jsonify(error="Completa los cuestionarios de clase. Desaprobarlos no bloquea tu avance."),409
    best_old,used=_best_final(enrollment); limit=3 if enrollment.status=="retake_authorized" else 2
    if used>=limit: return jsonify(error="Agotaste tus intentos autorizados. Contacta con soporte.",best_final_score=best_old),403
    qs=ExamQuestion.query.filter_by(course_id=enrollment.course_id,exam_type="final",published=True).filter(ExamQuestion.lesson_id.is_(None)).all()
    if not qs: return jsonify(error="Este curso todavía no tiene preguntas para el examen final."),409
    answers=(request.get_json(silent=True) or {}).get("answers") or {}
    score=round(sum(1 for q in qs if str(answers.get(str(q.id)))==str(q.correct_option))/len(qs)*20,2)
    db.session.add(ExamAttempt(enrollment_id=enrollment.id,attempt_type="final",score=score,passed=score>=13,answers_json=answers))
    best=max(score,best_old if best_old is not None else score); final_grade=round(.75*(avg if avg is not None else 20)+.25*best,2)
    passed=final_grade>=13
    if passed:
        enrollment.status="completed"
        if not Certificate.query.filter_by(enrollment_id=enrollment.id).first(): db.session.add(Certificate(enrollment_id=enrollment.id,eligible_at=utcnow()+timedelta(days=5)))
    elif used+1>=limit: enrollment.status="failed"
    db.session.commit()
    if passed:
        student=db.session.get(User,enrollment.user_id)
        course=db.session.get(Course,enrollment.course_id)
        if student and course:
            notify_admin_course_passed(student,course,enrollment,final_grade,best)
    return jsonify(score=score,best_final_score=best,class_average=avg,final_grade=final_grade,passed=passed,attempt_number=used+1,attempts_remaining=max(0,limit-used-1),minimum_score=13,message=("¡Curso aprobado! Nota final "+str(final_grade)+"/20. Certificado disponible en cinco días." if passed else ("Te queda un intento; se conservará la mejor nota." if used==0 else "Agotaste tus intentos. Solicita autorización a soporte.")))

@app.get("/api/certificates/<int:enrollment_id>")
@jwt_required()
def certificate(enrollment_id):
    user = current_user()
    enrollment = db.session.get(Enrollment, enrollment_id)
    cert = Certificate.query.filter_by(enrollment_id=enrollment_id).first()
    if not enrollment or enrollment.user_id != user.id or not cert:
        return jsonify(error="Certificado no encontrado."), 404
    if as_utc(cert.eligible_at) > utcnow():
        return jsonify(error="El certificado estará disponible después de cumplir los 5 días calendario.", available_at=cert.eligible_at.isoformat()), 403
    if not cert.issued_at:
        cert.issued_at = utcnow()
        db.session.commit()
    return jsonify(
        certificate_pdf_url=f"/api/certificates/{enrollment_id}/pdf",
        verification_url=f"/api/certificates/verify/{cert.verification_code}",
        verification_code=cert.verification_code,
        issued_at=cert.issued_at.isoformat()
    )

@app.get("/api/certificates/<int:enrollment_id>/pdf")
@jwt_required()
def certificate_pdf(enrollment_id):
    from io import BytesIO
    from reportlab.lib.pagesizes import landscape, A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image

    user = current_user()
    enrollment = db.session.get(Enrollment, enrollment_id)
    cert = Certificate.query.filter_by(enrollment_id=enrollment_id).first()
    if not enrollment or enrollment.user_id != user.id or not cert or not cert.issued_at:
        return jsonify(error="Certificado no disponible."), 404
    if cert.eligible_at > utcnow():
        return jsonify(error="Aún no se cumplen los cinco días calendario."), 403
    course = db.session.get(Course, enrollment.course_id)
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), rightMargin=55, leftMargin=55, topMargin=45, bottomMargin=45)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("CertTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=28, leading=34, alignment=TA_CENTER, textColor=colors.HexColor("#022c44"), spaceAfter=18)
    name_style = ParagraphStyle("CertName", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=24, leading=30, alignment=TA_CENTER, textColor=colors.HexColor("#0e7f83"), spaceBefore=12, spaceAfter=12)
    body_style = ParagraphStyle("CertBody", parent=styles["BodyText"], fontSize=13, leading=20, alignment=TA_CENTER)
    import qrcode
    verification_url = request.host_url.rstrip("/") + "/api/certificates/verify/" + cert.verification_code
    qr_buffer = BytesIO()
    qrcode.make(verification_url).save(qr_buffer, format="PNG")
    qr_buffer.seek(0)
    story = [
        Paragraph("GEOSPATIAL_PERU", title_style),
        Paragraph("CERTIFICADO DE APROBACIÓN", styles["Heading2"]),
        Spacer(1, 20),
        Paragraph("Se otorga el presente certificado a", body_style),
        Spacer(1, 8),
        Paragraph(user.name.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), name_style),
        Paragraph("Por haber aprobado satisfactoriamente el curso", body_style),
        Spacer(1, 8),
        Paragraph("<b>" + (course.title if course else enrollment.course_id).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") + "</b>", body_style),
        Spacer(1, 25),
        Paragraph("Emitido el " + cert.issued_at.strftime("%d/%m/%Y") + " · Código de verificación: " + cert.verification_code, body_style),
        Spacer(1, 8),
        Paragraph("Escanea el código QR para verificar la autenticidad del certificado.", ParagraphStyle("Verify", parent=body_style, fontSize=9)),
        Spacer(1, 8),
        Image(qr_buffer, width=82, height=82),
        Spacer(1, 12),
        Table([["GEOSPATIAL_PERU · Formación en SIG y Teledetección"]], colWidths=[650], style=TableStyle([
            ("ALIGN", (0,0), (-1,-1), "CENTER"), ("TEXTCOLOR", (0,0), (-1,-1), colors.HexColor("#5b6b7a")),
            ("LINEABOVE", (0,0), (-1,-1), 1, colors.HexColor("#c9a24b")), ("TOPPADDING", (0,0), (-1,-1), 12)
        ]))
    ]
    doc.build(story)
    buffer.seek(0)
    return send_file(buffer, mimetype="application/pdf", as_attachment=True, download_name="Certificado_GEOSPATIAL_PERU.pdf")

@app.get("/api/certificates/verify/<code>")
def verify_certificate(code):
    cert = Certificate.query.filter_by(verification_code=code.upper()).first()
    if not cert or not cert.issued_at:
        return jsonify(valid=False), 404
    enrollment = db.session.get(Enrollment, cert.enrollment_id)
    user = db.session.get(User, enrollment.user_id) if enrollment else None
    course = db.session.get(Course, enrollment.course_id) if enrollment else None
    return jsonify(valid=True, holder=user.name if user else None, course=course.title if course else None, issued_at=cert.issued_at.isoformat(), issuer="GEOSPATIAL_PERU", verification_code=cert.verification_code)

@app.get("/api/admin/stats")
@admin_required
def admin_stats():
    return jsonify(
        students=User.query.filter_by(role="student").count(),
        courses=Course.query.filter_by(active=True).count(),
        pending=Enrollment.query.filter_by(status="pending_payment").count(),
        active=Enrollment.query.filter_by(status="approved").count(),
        failed=Enrollment.query.filter_by(status="failed").count(),
        passed=Enrollment.query.filter_by(status="completed").count()
    )

@app.get("/api/admin/enrollments")
@admin_required
def admin_enrollments():
    rows = Enrollment.query.order_by(Enrollment.enrolled_at.desc()).all()
    output=[]
    for e in rows:
        student=db.session.get(User,e.user_id); course=db.session.get(Course,e.course_id)
        class_avg,required,completed=_class_grade(e); best_final,used=_best_final(e)
        final_grade=round(.75*(class_avg if class_avg is not None else 0)+.25*best_final,2) if class_avg is not None and best_final is not None else None
        output.append({"id":e.id,"student":student.email if student else "","student_name":student.name if student else "","course_id":e.course_id,"course_title":course.title if course else e.course_id,"status":e.status,"payment_reference":e.payment_reference,"payment_notes":e.payment_notes,"enrolled_at":e.enrolled_at.isoformat() if e.enrolled_at else None,"class_average":class_avg,"class_quizzes_required":required,"class_quizzes_completed":completed,"best_final_score":best_final,"final_attempts_used":used,"final_grade":final_grade})
    return jsonify(enrollments=output)

@app.post("/api/admin/enrollments/<int:enrollment_id>/approve")
@admin_required
def approve_enrollment(enrollment_id):
    e = db.session.get(Enrollment, enrollment_id)
    if not e:
        return jsonify(error="Matrícula no encontrada."), 404
    e.status, e.approved_at = "approved", utcnow()
    db.session.commit()
    return jsonify(message="Pago validado y acceso habilitado.")

@app.post("/api/admin/enrollments/<int:enrollment_id>/disable")
@admin_required
def disable_enrollment(enrollment_id):
    enrollment = db.session.get(Enrollment, enrollment_id)
    if not enrollment:
        return jsonify(error="Matrícula no encontrada."), 404
    if enrollment.status == "completed":
        return jsonify(error="El curso ya fue aprobado. No se revoca automáticamente un certificado emitido."), 409
    enrollment.status = "suspended"
    db.session.commit()
    return jsonify(message="Acceso al curso deshabilitado. Se conservaron cuenta y progreso.")


@app.post("/api/admin/enrollments/<int:enrollment_id>/authorize-retake")
@admin_required
def authorize_retake(enrollment_id):
    e = db.session.get(Enrollment, enrollment_id)
    if not e or e.status != "failed":
        return jsonify(error="Solo se puede autorizar una matrícula desaprobada."), 409
    e.status = "retake_authorized"
    db.session.commit()
    return jsonify(message="Nuevo intento autorizado.")

@app.post("/api/admin/courses")
@admin_required
def admin_create_course():
    data = request.get_json(silent=True) or {}
    required = ("id", "title")
    if any(not data.get(k) for k in required) or db.session.get(Course, data.get("id")):
        return jsonify(error="ID y título son obligatorios; el ID debe ser único."), 400
    c = Course(id=data["id"], title=data["title"], description=data.get("description", ""), price_pen=data.get("price_pen", 0), duration=data.get("duration", ""))
    db.session.add(c)
    db.session.commit()
    return jsonify(message="Curso creado."), 201

@app.get("/api/admin/students")
@admin_required
def admin_list_students():
    users = User.query.filter_by(role="student").order_by(User.name, User.email).all()
    output = []
    for user in users:
        enrollments = Enrollment.query.filter_by(user_id=user.id).order_by(Enrollment.enrolled_at.desc()).all()
        courses = []
        for enrollment in enrollments:
            course = db.session.get(Course, enrollment.course_id)
            courses.append({
                "enrollment_id": enrollment.id,
                "course_id": enrollment.course_id,
                "course_title": course.title if course else enrollment.course_id,
                "status": enrollment.status,
                "approved_at": enrollment.approved_at.isoformat() if enrollment.approved_at else None
            })
        output.append({"id": user.id, "name": user.name, "email": user.email, "created_at": user.created_at.isoformat() if user.created_at else None, "courses": courses})
    return jsonify(students=output)


@app.post("/api/admin/students")
@admin_required
def admin_create_student():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if not name or len(name) > 140 or "@" not in email or len(password) < 10:
        return jsonify(error="Completa nombre, correo válido y contraseña de al menos 10 caracteres."), 400
    if User.query.filter(func.lower(User.email) == email).first():
        return jsonify(error="Ya existe una cuenta con ese correo. Busca al alumno en la gestión de accesos."), 409
    user = User(name=name, email=email, password_hash=generate_password_hash(password), role="student")
    db.session.add(user)
    db.session.commit()
    return jsonify(message="Cuenta de alumno creada. Ahora puedes habilitar uno o varios cursos.", student=user_payload(user)), 201


@app.post("/api/admin/students/<int:user_id>/courses")
@admin_required
def admin_set_student_course_access(user_id):
    user = db.session.get(User, user_id)
    data = request.get_json(silent=True) or {}
    course = db.session.get(Course, data.get("course_id"))
    action = (data.get("action") or "enable").strip().lower()
    if not user or user.role != "student":
        return jsonify(error="Alumno no encontrado."), 404
    if not course:
        return jsonify(error="Selecciona un curso válido."), 404
    if action not in ("enable", "disable"):
        return jsonify(error="Acción no válida."), 400

    enrollment = enrollment_for(user.id, course.id)
    if action == "enable":
        if enrollment:
            if enrollment.status == "completed":
                return jsonify(error="Este alumno ya aprobó el curso. No se reinicia el acceso ni se modifica su certificado."), 409
            enrollment.status = "approved"
            enrollment.approved_at = utcnow()
            enrollment.payment_notes = ((enrollment.payment_notes or "") + "\\nAcceso habilitado por administración.").strip()
        else:
            enrollment = Enrollment(
                user_id=user.id, course_id=course.id, status="approved",
                approved_at=utcnow(),
                payment_notes="Acceso habilitado por administración tras validar la compra."
            )
            db.session.add(enrollment)
        db.session.commit()
        return jsonify(message="Curso habilitado para el alumno.", enrollment_id=enrollment.id, status=enrollment.status)

    if not enrollment:
        return jsonify(error="Este alumno todavía no tiene una matrícula en ese curso."), 404
    if enrollment.status == "completed":
        return jsonify(error="El curso ya figura como aprobado. No se revoca automáticamente un certificado emitido; contacta con soporte si necesitas revisar este caso."), 409
    enrollment.status = "suspended"
    db.session.commit()
    return jsonify(message="Acceso al curso deshabilitado. La cuenta y el progreso se conservaron.", status=enrollment.status)


@app.post("/api/admin/lessons")
@admin_required
def admin_create_lesson():
    data = request.form if request.form else (request.get_json(silent=True) or {})
    course_id = data.get("course_id")
    title = (data.get("title") or "").strip()
    course = db.session.get(Course, course_id)
    if not course or not title:
        return jsonify(error="Curso y título son obligatorios."), 400
    content_url = (data.get("content_url") or "").strip()
    material = request.files.get("material")
    uploaded = False
    if material and material.filename:
        if not material.filename.lower().endswith(".pdf") or material.mimetype not in ("application/pdf", "application/octet-stream"):
            return jsonify(error="Solo se permiten archivos PDF."), 400
        material.stream.seek(0, os.SEEK_END)
        size = material.stream.tell()
        material.stream.seek(0)
        if size > 25 * 1024 * 1024:
            return jsonify(error="El PDF supera el límite de 25 MB."), 413
        endpoint = os.getenv("AWS_ENDPOINT_URL_S3", "").strip()
        bucket = os.getenv("S3_BUCKET", "geospatial-peru-materiales").strip()
        access = os.getenv("AWS_ACCESS_KEY_ID", "")
        secret = os.getenv("AWS_SECRET_ACCESS_KEY", "")
        if not endpoint or not access or not secret:
            return jsonify(error="Falta configurar el almacenamiento S3 en Render."), 503
        client = boto3.client("s3", endpoint_url=endpoint, region_name=os.getenv("AWS_REGION", "us-east-1"), aws_access_key_id=access, aws_secret_access_key=secret)
        key = "cursos/" + course_id + "/" + uuid.uuid4().hex + ".pdf"
        try:
            client.put_object(Bucket=bucket, Key=key, Body=material.stream, ContentType="application/pdf", ContentDisposition="inline")
        except (BotoCoreError, ClientError):
            app.logger.exception("Error al subir material PDF a Object Storage")
            return jsonify(error="No se pudo guardar el PDF. Verifica bucket y credenciales S3 en Render."), 502
        content_url = "s3://" + bucket + "/" + key
        uploaded = True
    lesson = Lesson(course_id=course_id, title=title, description=data.get("description", ""), content_url=content_url, youtube_url=(data.get("youtube_url") or "").strip(), drive_url=(data.get("drive_url") or "").strip(), position=max(1, int(data.get("position", 1))), published=data.get("published") in (True, "true", "on", "1"))
    db.session.add(lesson)
    db.session.commit()
    return jsonify(lesson_id=lesson.id, uploaded=uploaded), 201

@app.get("/api/admin/lessons")
@admin_required
def admin_list_lessons():
    course_id = request.args.get("course_id", "").strip()
    query = Lesson.query
    if course_id:
        query = query.filter_by(course_id=course_id)
    rows = query.order_by(Lesson.course_id, Lesson.position, Lesson.id).all()
    return jsonify(lessons=[{"id": x.id, "course_id": x.course_id, "title": x.title, "description": x.description, "content_url": x.content_url or "", "youtube_url": x.youtube_url or "", "drive_url": x.drive_url or "", "position": x.position, "published": x.published} for x in rows])

@app.put("/api/admin/lessons/<int:lesson_id>")
@admin_required
def admin_update_lesson(lesson_id):
    lesson = db.session.get(Lesson, lesson_id)
    if not lesson:
        return jsonify(error="Sesión no encontrada."), 404
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    if not title:
        return jsonify(error="El título de la sesión es obligatorio."), 400
    lesson.title = title[:180]
    lesson.description = data.get("description", "")
    lesson.youtube_url = (data.get("youtube_url") or "").strip()
    lesson.drive_url = (data.get("drive_url") or "").strip()
    try:
        lesson.position = max(1, int(data.get("position", lesson.position or 1)))
    except (TypeError, ValueError):
        return jsonify(error="El orden debe ser un número entero."), 400
    lesson.published = bool(data.get("published", False))
    db.session.commit()
    return jsonify(message="Sesión actualizada correctamente.")

@app.delete("/api/admin/lessons/<int:lesson_id>")
@admin_required
def admin_delete_lesson(lesson_id):
    lesson = db.session.get(Lesson, lesson_id)
    if not lesson:
        return jsonify(error="Sesión no encontrada."), 404
    old_url = lesson.content_url or ""
    if old_url.startswith("s3://"):
        bucket, key = old_url[5:].split("/", 1)
        try:
            client = boto3.client("s3", endpoint_url=os.getenv("AWS_ENDPOINT_URL_S3"), region_name=os.getenv("AWS_REGION", "us-east-1"), aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"), aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"))
            client.delete_object(Bucket=bucket, Key=key)
        except (BotoCoreError, ClientError):
            app.logger.exception("No se pudo eliminar el PDF asociado a la sesión")
            return jsonify(error="No se pudo eliminar el PDF. La sesión se conservó."), 502
    db.session.delete(lesson)
    db.session.commit()
    return jsonify(message="Sesión y su PDF eliminados.")

@app.delete("/api/admin/lessons/<int:lesson_id>/material")
@admin_required
def admin_delete_lesson_material(lesson_id):
    lesson = db.session.get(Lesson, lesson_id)
    if not lesson:
        return jsonify(error="Lección no encontrada."), 404
    old_url = lesson.content_url or ""
    if old_url.startswith("s3://"):
        bucket, key = old_url[5:].split("/", 1)
        try:
            client = boto3.client("s3", endpoint_url=os.getenv("AWS_ENDPOINT_URL_S3"), region_name=os.getenv("AWS_REGION", "us-east-1"), aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"), aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"))
            client.delete_object(Bucket=bucket, Key=key)
        except (BotoCoreError, ClientError):
            app.logger.exception("Error al eliminar material PDF de Object Storage")
            return jsonify(error="No se pudo eliminar el archivo del almacenamiento. No se modificó la lección."), 502
    lesson.content_url = ""
    db.session.commit()
    return jsonify(message="Material eliminado. La lección se conservó.")

@app.put("/api/admin/lessons/<int:lesson_id>/material")
@admin_required
def admin_replace_lesson_material(lesson_id):
    lesson = db.session.get(Lesson, lesson_id)
    if not lesson:
        return jsonify(error="Lección no encontrada."), 404
    material = request.files.get("material")
    if not material or not material.filename:
        return jsonify(error="Selecciona el nuevo archivo PDF."), 400
    if not material.filename.lower().endswith(".pdf") or material.mimetype not in ("application/pdf", "application/octet-stream"):
        return jsonify(error="Solo se permiten archivos PDF."), 400
    material.stream.seek(0, os.SEEK_END)
    size = material.stream.tell()
    material.stream.seek(0)
    if size > 25 * 1024 * 1024:
        return jsonify(error="El PDF supera el límite de 25 MB."), 413
    if material.stream.read(5) != b"%PDF-":
        return jsonify(error="El archivo no parece ser un PDF válido."), 400
    material.stream.seek(0)
    endpoint = os.getenv("AWS_ENDPOINT_URL_S3", "").strip()
    bucket = os.getenv("S3_BUCKET", "geospatial-peru-materiales").strip()
    access, secret = os.getenv("AWS_ACCESS_KEY_ID", ""), os.getenv("AWS_SECRET_ACCESS_KEY", "")
    if not endpoint or not access or not secret:
        return jsonify(error="Falta configurar el almacenamiento S3 en Render."), 503
    client = boto3.client("s3", endpoint_url=endpoint, region_name=os.getenv("AWS_REGION", "us-east-1"), aws_access_key_id=access, aws_secret_access_key=secret)
    key = "cursos/" + lesson.course_id + "/" + uuid.uuid4().hex + ".pdf"
    try:
        client.put_object(Bucket=bucket, Key=key, Body=material.stream, ContentType="application/pdf", ContentDisposition="inline")
    except (BotoCoreError, ClientError):
        app.logger.exception("Error al reemplazar material PDF en Object Storage")
        return jsonify(error="No se pudo guardar el nuevo PDF. El material anterior se conserva."), 502
    old_url = lesson.content_url or ""
    lesson.content_url = "s3://" + bucket + "/" + key
    db.session.commit()
    if old_url.startswith("s3://"):
        old_bucket, old_key = old_url[5:].split("/", 1)
        try:
            client.delete_object(Bucket=old_bucket, Key=old_key)
        except (BotoCoreError, ClientError):
            app.logger.exception("El nuevo PDF quedó guardado, pero no se pudo limpiar el archivo anterior")
    return jsonify(message="Material PDF reemplazado correctamente.")

def _question_data():
    if request.form:
        import json
        data=request.form.to_dict()
        try: data["options"]=json.loads(data.get("options","[]")); data["options_media"]=json.loads(data.get("options_media","[]"))
        except Exception: return None
        return data
    return request.get_json(silent=True) or {}

def _save_eval_media(course_id,file):
    import os
    ext=os.path.splitext(file.filename.lower())[1]
    types={".png":"image/png",".jpg":"image/jpeg",".jpeg":"image/jpeg",".webp":"image/webp",".mp4":"video/mp4",".pdf":"application/pdf",".txt":"text/plain",".py":"text/x-python",".r":"text/plain",".csv":"text/csv"}
    if ext not in types: raise ValueError("Formato permitido: imagen, MP4, PDF, TXT, PY, R o CSV.")
    file.stream.seek(0,2); size=file.stream.tell(); file.stream.seek(0)
    if size>(100*1024*1024 if ext==".mp4" else 25*1024*1024): raise ValueError("Archivo supera el límite permitido.")
    endpoint=os.getenv("AWS_ENDPOINT_URL_S3","").strip(); bucket=os.getenv("S3_BUCKET","geospatial-peru-materiales").strip()
    if not endpoint or not os.getenv("AWS_ACCESS_KEY_ID") or not os.getenv("AWS_SECRET_ACCESS_KEY"): raise RuntimeError("Configura almacenamiento S3 en Render.")
    key="evaluaciones/"+course_id+"/"+uuid.uuid4().hex+ext
    client=boto3.client("s3",endpoint_url=endpoint,region_name=os.getenv("AWS_REGION","us-east-1"),aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"))
    client.put_object(Bucket=bucket,Key=key,Body=file.stream,ContentType=types[ext])
    return "s3://"+bucket+"/"+key,types[ext]

@app.get("/api/admin/questions")
@admin_required
def admin_list_questions():
    cid=request.args.get("course_id","").strip(); query=ExamQuestion.query
    if cid: query=query.filter_by(course_id=cid)
    rows=query.order_by(ExamQuestion.exam_type,ExamQuestion.lesson_id,ExamQuestion.position,ExamQuestion.id).all()
    return jsonify(questions=[{"id":q.id,"course_id":q.course_id,"lesson_id":q.lesson_id,"exam_type":q.exam_type or "final","question_type":q.question_type or "multiple_choice","prompt":q.prompt,"options":q.options_json,"correct_option":q.correct_option,"explanation":q.explanation or "","media_url":q.media_url or "","media_type":q.media_type or "","options_media":q.options_media_json or [],"position":q.position or 1,"published":q.published is not False} for q in rows])

@app.post("/api/admin/questions")
@admin_required
def admin_create_question():
    data=_question_data()
    if not data or not db.session.get(Course,data.get("course_id")) or not (data.get("prompt") or "").strip() or not isinstance(data.get("options"),list) or len(data["options"])<2: return jsonify(error="Curso, pregunta y dos alternativas son obligatorios."),400
    try: answer=int(data.get("correct_option",-1)); lesson_id=int(data["lesson_id"]) if data.get("lesson_id") else None; position=max(1,int(data.get("position",1)))
    except (TypeError,ValueError): return jsonify(error="Respuesta, clase u orden no válido."),400
    typ=data.get("exam_type","final")
    if typ not in ("class","final") or (typ=="class" and not lesson_id) or (typ=="final" and lesson_id): return jsonify(error="El cuestionario de clase requiere sesión; el examen final no."),400
    if answer<0 or answer>=len(data["options"]): return jsonify(error="Respuesta correcta no válida."),400
    media=(data.get("media_url") or "").strip(); media_type=(data.get("media_type") or "").strip()
    if request.files.get("media") and request.files["media"].filename:
        try: media,media_type=_save_eval_media(data["course_id"],request.files["media"])
        except Exception as exc: return jsonify(error=str(exc)),400
    option_media=[]
    for option_file in request.files.getlist("option_media"):
        if option_file and option_file.filename:
            try:
                option_url,option_type=_save_eval_media(data["course_id"],option_file)
                option_media.append({"url":option_url,"type":option_type})
            except Exception as exc: return jsonify(error=str(exc)),400
    q=ExamQuestion(course_id=data["course_id"],lesson_id=lesson_id,exam_type=typ,question_type=data.get("question_type","multiple_choice"),prompt=data["prompt"],options_json=data["options"],correct_option=answer,explanation=data.get("explanation",""),media_url=media,media_type=media_type,options_media_json=option_media or data.get("options_media") or [],position=position,published=str(data.get("published","true")).lower() not in ("false","0","off"))
    db.session.add(q); db.session.commit(); return jsonify(question_id=q.id),201

@app.put("/api/admin/questions/<int:qid>")
@admin_required
def admin_update_question(qid):
    q=db.session.get(ExamQuestion,qid)
    if not q: return jsonify(error="Pregunta no encontrada."),404
    data=_question_data() or {}
    if "prompt" in data: q.prompt=data["prompt"]
    if "question_type" in data: q.question_type=data["question_type"]
    if "options" in data: q.options_json=data["options"]
    if "correct_option" in data: q.correct_option=int(data["correct_option"])
    if q.correct_option<0 or q.correct_option>=len(q.options_json): return jsonify(error="Respuesta correcta no válida."),400
    if "explanation" in data: q.explanation=data["explanation"]
    if "position" in data: q.position=max(1,int(data["position"]))
    if "published" in data: q.published=str(data["published"]).lower() not in ("false","0","off")
    if "options_media" in data: q.options_media_json=data["options_media"] or []
    if "media_url" in data: q.media_url=data["media_url"]
    if "media_type" in data: q.media_type=data["media_type"]
    if request.files.get("media") and request.files["media"].filename:
        try: q.media_url,q.media_type=_save_eval_media(q.course_id,request.files["media"])
        except Exception as exc: return jsonify(error=str(exc)),400
    option_media=[]
    for option_file in request.files.getlist("option_media"):
        if option_file and option_file.filename:
            try:
                option_url,option_type=_save_eval_media(q.course_id,option_file)
                option_media.append({"url":option_url,"type":option_type})
            except Exception as exc: return jsonify(error=str(exc)),400
    if option_media: q.options_media_json=option_media
    db.session.commit(); return jsonify(message="Pregunta actualizada.")

@app.delete("/api/admin/questions/<int:qid>")
@admin_required
def admin_delete_question(qid):
    q=db.session.get(ExamQuestion,qid)
    if not q: return jsonify(error="Pregunta no encontrada."),404
    db.session.delete(q); db.session.commit(); return jsonify(message="Pregunta eliminada.")

def seed_courses():
    courses = [
        ("introduccion-qgis","Introducción a QGIS","Capas, proyecciones y mapas.",0,"1 semana"),
        ("google-earth-engine-inicio","Primeros pasos en Google Earth Engine","Visualización de imágenes satelitales.",0,"1 semana"),
        ("arcgis-basico","ArcGIS Básico","Fundamentos de análisis espacial con ArcGIS.",30,"3 semanas"),
        ("analisis-ambiental-cambios","Análisis Ambiental y Detección de Cambios","Landsat, Sentinel e índices espectrales.",30,"3 semanas"),
        ("fundamentos-teledeteccion","Fundamentos de Teledetección","Bandas, firmas espectrales e índices.",0,"6 semanas"),
        ("python-sig","Python para SIG","GeoPandas, Rasterio y automatización.",0,"6 semanas"),
        ("arcgis-intermedio","ArcGIS Intermedio y Cartografía Temática","Geoprocesos y cartografía profesional.",90,"8 semanas"),
        ("gee-avanzado","Google Earth Engine Avanzado","Series temporales y clasificación.",120,"8 semanas"),
        ("ruta-sig","Ruta SIG desde cero","Ruta de aprendizaje de SIG.",0,"12 semanas"),
        ("comunidad-geospatial","Comunidad Geospatial: Proyectos Abiertos","Proyectos colaborativos.",0,"12 semanas"),
        ("especializacion-teledeteccion","Especialización en Teledetección Ambiental","Preprocesamiento, índices y cambios.",350,"16 semanas"),
        ("diplomado-sig-geovisores","Diplomado en SIG y Geovisores Web","Bases de datos, APIs y mapas web.",480,"20 semanas"),
    ]
    for item in courses:
        if not db.session.get(Course, item[0]):
            db.session.add(Course(id=item[0], title=item[1], description=item[2], price_pen=item[3], duration=item[4]))
    db.session.commit()

with app.app_context():
    db.create_all()
    schema_additions={"exam_question":{"lesson_id":"INTEGER","exam_type":"VARCHAR(16) NOT NULL DEFAULT 'final'","media_url":"TEXT DEFAULT ''","media_type":"VARCHAR(40) DEFAULT ''","question_type":"VARCHAR(40) DEFAULT 'multiple_choice'","options_media_json":"JSON","position":"INTEGER DEFAULT 1","published":"BOOLEAN DEFAULT TRUE"},"exam_attempt":{"lesson_id":"INTEGER","attempt_type":"VARCHAR(16) NOT NULL DEFAULT 'final'"}}
    with db.engine.begin() as connection:
        for table,columns in schema_additions.items():
            existing={x["name"] for x in inspect(db.engine).get_columns(table)}
            for name,sqltype in columns.items():
                if name not in existing: connection.execute(text("ALTER TABLE "+table+" ADD COLUMN "+name+" "+sqltype))
    lesson_columns = {column["name"] for column in inspect(db.engine).get_columns("lesson")}
    with db.engine.begin() as connection:
        if "youtube_url" not in lesson_columns:
            connection.execute(text("ALTER TABLE lesson ADD COLUMN youtube_url TEXT"))
        if "drive_url" not in lesson_columns:
            connection.execute(text("ALTER TABLE lesson ADD COLUMN drive_url TEXT"))
    seed_courses()
    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    admin_password = os.getenv("ADMIN_PASSWORD", "")
    if admin_email and admin_password and not User.query.filter_by(email=admin_email).first():
        db.session.add(User(name="Administrador GEOSPATIAL_PERU", email=admin_email, password_hash=generate_password_hash(admin_password), role="admin"))
        db.session.commit()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
