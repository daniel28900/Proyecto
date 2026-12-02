import sqlite3  # Uso SQLite para guardar usuarios e invitaciones
from contextlib import closing  # Cierro la conexión aunque ocurra un error
from datetime import datetime, timedelta, timezone  # Uso para manejar fechas y vencimientos
from hashlib import sha256  # Saco huellas seguras para los códigos
import hmac  # Comparo tokens CSRF de forma segura
import os  # Leo opciones de configuración del entorno
from pathlib import Path  # Construye rutas de archivos compatibles con Windows
import re  # Checo el formato básico del correo
import secrets  # Genero tokens; aquí los uso para los códigos aleatorios

from flask import (  # Uso varias herramientas de Flask para crear rutas y páginas
    Flask,  # Armo la aplicación web
    abort,  # Manda un error HTTP y detiene la petición
    flash,  # Muestro mensajes temporales en las páginas
    g,  # Guardo datos disponibles durante una petición
    jsonify,  # Regresa respuestas JSON
    redirect,  # Mando el navegador a otra ruta
    render_template,  # Muestro una plantilla HTML
    request,  # Leo lo que manda el navegador
    session,  # Guardo la sesión de la persona que inició sesión
    send_from_directory,  # Mando archivos desde las carpetas del proyecto
    url_for,  # Armo una ruta usando el nombre de una función
)  # Aquí termina la lista de herramientas de Flask
from flask_login import (
    LoginManager,
    UserMixin,
    current_user,
    login_user,
    logout_user,
)
from jinja2 import ChoiceLoader, FileSystemLoader  # Deja cargar el perfil desde usuario
from werkzeug.security import (  # Uso estas funciones para proteger contraseñas
    check_password_hash,  # Checo si la contraseña coincide
    generate_password_hash,  # Guardo la contraseña como un hash seguro
)  # Aquí termina la lista de funciones de seguridad

app = Flask(__name__)  # Armo la aplicación Flask
CODIGO_ADMINISTRADORA = "TEP-ADMIN-482910"  # Dejo fijo el código para crear la primera cuenta administradora
CARPETA_MEMORAMA = Path(app.root_path) / "memorama"  # Guardo la carpeta del juego
CARPETA_SABER_MAS = Path(app.root_path) / "sabermas" / "drogashtml"  # Guardo la carpeta de Saber más
CARPETA_INGLES = Path(app.root_path) / "inglés_español"  # Guardo la carpeta bilingüe
CARPETA_USUARIO = Path(app.root_path) / "usuario"  # Guardo la carpeta del perfil
CARPETA_INSTANCIA = Path(app.instance_path)  # Pongo la carpeta de datos privados de Flask
CARPETA_INSTANCIA.mkdir(parents=True, exist_ok=True)  # Armo esa carpeta si aún no existe


def cargar_clave():  # Saco la clave que protege las sesiones
    clave_configurada = os.environ.get("FLASK_SECRET_KEY")  # Reviso si se configuró una clave
    if clave_configurada:  # Si hay una clave en el entorno, uso esa
        return clave_configurada  # Regresa la clave configurada

    archivo_clave = CARPETA_INSTANCIA / "flask_secret.key"  # Pongo el archivo para guardar la clave
    if not archivo_clave.exists():  # Checo si es el primer inicio de la aplicación
        archivo_clave.write_text(secrets.token_hex(32), encoding="utf-8")  # Genero una clave y la guardo
    return archivo_clave.read_text(encoding="utf-8").strip()  # Leo la misma clave cada vez que inicia la app


app.config.update(  # Dejo listas la base de datos y la seguridad de las sesiones
    RUTA_BASE_DATOS=os.environ.get(  # Deja cambiar la ubicación de SQLite
        "DATABASE_PATH", str(Path(app.root_path) / "usuarios.db")  # Si no pongo otra, uso esta base
    ),  # Aquí termina la configuración de la ruta de SQLite
    SECRET_KEY=cargar_clave(),  # Firmo las cookies de sesión
    SESSION_COOKIE_HTTPONLY=True,  # Así evito que JavaScript lea la cookie de sesión
    SESSION_COOKIE_SAMESITE="Lax",  # Limito el envío de cookies desde otros sitios
)  # Aquí termina la configuración de Flask
login_manager = LoginManager()
login_manager.init_app(app)
app.jinja_loader = ChoiceLoader(  # Busco plantillas en más de una carpeta
    [app.jinja_loader, FileSystemLoader(str(CARPETA_USUARIO))]  # Agrego la carpeta del perfil
)  # Aquí termina la configuración de plantillas


# Compatible con Flask-Login y las plantillas actuales
class Usuario(UserMixin):
    def __init__(self, id, name, email, role):  # Guardo los datos que identifican a la cuenta
        self.id = id
        self.name = name
        self.email = email
        self.role = role

    def __getitem__(self, campo):  # Permito leer los datos como si fueran un diccionario
        return getattr(self, campo)


def hora_actual():  # Saco la fecha actual en UTC
    return datetime.now(timezone.utc)  # Regresa la fecha con zona horaria


def conectar_base_datos():  # Abro una conexión a la base de datos SQLite
    conexion = sqlite3.connect(app.config["RUTA_BASE_DATOS"], timeout=10)  # Abro el archivo de la base
    conexion.row_factory = sqlite3.Row  # Deja leer columnas por nombre
    cursor = conexion.cursor()  # Armo un cursor para ejecutar SQL
    cursor.execute("PRAGMA foreign_keys = ON")  # Activo las relaciones entre tablas
    cursor.close()  # Cierro el cursor temporal de configuración
    return conexion  # Regresa la conexión para usarla en una ruta


@login_manager.user_loader
def cargar_usuario(id_usuario):  # Busco en SQLite la cuenta que Flask-Login necesita
    try:
        id_usuario = int(id_usuario)
    except (TypeError, ValueError):
        return None

    with closing(conectar_base_datos()) as conexion:
        cursor = conexion.cursor()
        cursor.execute(
            "SELECT id, name, email, role FROM users WHERE id = ?",
            (id_usuario,),
        )
        fila = cursor.fetchone()

    if fila is None:
        return None
    return Usuario(fila["id"], fila["name"], fila["email"], fila["role"])


def error_registro(mensaje):  # Preparo un error para mostrarlo en el registro
    flash(mensaje, "error")  # Guardo el mensaje para la siguiente página
    return render_template("registrarse.html"), 400  # Vuelve al registro con error HTTP 400


def crear_hash_codigo(codigo):  # Creo la huella del código de invitación
    return sha256(codigo.encode("utf-8")).hexdigest()  # Regresa el hash, no el código original


def crear_codigo_invitacion():  # Genero un código corto para invitar a una persona
    caracteres = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # Quito caracteres fáciles de confundir
    codigo = "".join(secrets.choice(caracteres) for _ in range(10))  # Elijo diez caracteres al azar
    return f"{codigo[:5]}-{codigo[5:]}"  # Lo separo en dos partes para copiarlo fácil


def iniciar_base_datos():  # Aquí armo las tablas y dejo lista la invitación inicial si hace falta
    Path(app.config["RUTA_BASE_DATOS"]).parent.mkdir(parents=True, exist_ok=True)  # Armo la carpeta de SQLite
    with closing(conectar_base_datos()) as conexion:  # Abro la conexión y se cierra al salir
        cursor = conexion.cursor()  # Armo el cursor que ejecuta las consultas
        cursor.executescript(  # Armo las tablas de usuarios e invitaciones
            """-- Aquí empieza el conjunto de instrucciones SQL
            CREATE TABLE IF NOT EXISTS users ( -- Guardo las cuentas registradas
                id INTEGER PRIMARY KEY, -- Identifica cada cuenta
                name TEXT NOT NULL, -- Guardo el nombre mostrado en el perfil
                email TEXT NOT NULL UNIQUE, -- Guardo un correo único por cuenta
                password_hash TEXT NOT NULL, -- Guardo la contraseña protegida
                role TEXT NOT NULL CHECK (role IN ('admin', 'user')), -- Dice si la cuenta es admin o usuario
                created_at TEXT NOT NULL -- Guardo cuándo se creó la cuenta
            ); -- Aquí termina la tabla de usuarios

            CREATE TABLE IF NOT EXISTS invitations ( -- Guardo los códigos y su estado
                code_hash TEXT PRIMARY KEY, -- Guardo la huella del código, nunca el código original
                role TEXT NOT NULL CHECK (role IN ('admin', 'user')), -- Pongo qué cuenta permite crear
                created_by INTEGER REFERENCES users(id), -- Anoto quién hizo la invitación
                created_at TEXT NOT NULL, -- Anoto cuándo se hizo
                expires_at TEXT NOT NULL, -- Anoto cuándo vence
                used_at TEXT, -- Queda vacío hasta que alguien lo use
                used_by INTEGER REFERENCES users(id) -- Anoto qué cuenta usó el código
            ); -- Aquí termina la tabla de invitaciones

            CREATE INDEX IF NOT EXISTS invitations_expiry -- Acelera búsquedas de códigos activos
                ON invitations (expires_at, used_at); -- Así encuentro rápido los códigos vigentes

            CREATE TABLE IF NOT EXISTS registros (
                id INTEGER PRIMARY KEY,
                user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                nombre TEXT NOT NULL,
                correo TEXT NOT NULL,
                telefono TEXT NOT NULL,
                edad INTEGER,
                deporte TEXT NOT NULL,
                comentario TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS agendacitas (
                id INTEGER PRIMARY KEY,
                user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                nombre TEXT NOT NULL,
                correo TEXT NOT NULL,
                telefono TEXT NOT NULL,
                fecha TEXT NOT NULL,
                hora TEXT NOT NULL,
                motivo TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """  # Aquí termina el conjunto de instrucciones SQL
        )  # Corro la creación de tablas e índice
        fecha = hora_actual()  # Saco la hora para revisar la invitación inicial
        cursor.execute(  # Busco una cuenta administradora ya creada
            "SELECT 1 FROM users WHERE role = 'admin' LIMIT 1"  # Con saber si existe basta
        )  # Corro la búsqueda del administrador
        existe_admin = cursor.fetchone()  # Guardo el resultado de esa búsqueda
        if not existe_admin:  # Dejo listo el código mientras aún no exista una administradora
            codigo_hash = crear_hash_codigo(CODIGO_ADMINISTRADORA)  # Guardo una huella del código fijo
            vencimiento = datetime.max.replace(tzinfo=timezone.utc).isoformat(timespec="seconds")  # Pongo una fecha muy lejana para que no caduque
            cursor.execute(  # Busco si el código fijo ya está guardado
                "SELECT used_at FROM invitations WHERE code_hash = ?",  # Reviso si ya se usó
                (codigo_hash,),  # Busco usando la huella del código
            )  # Corro la búsqueda del código fijo
            codigo_guardado = cursor.fetchone()  # Guardo el resultado de la búsqueda

            if codigo_guardado and codigo_guardado["used_at"] is not None:  # No vuelvo a activar un código que ya se usó
                return  # Termino porque un código usado no se debe reutilizar

            cursor.execute(  # Busco una invitación inicial todavía sin usar
                """-- Aquí empieza la consulta SQL
                SELECT code_hash FROM invitations -- Reviso los códigos guardados
                WHERE role = 'admin' AND used_at IS NULL -- Solo tomo un código de administradora sin usar
                ORDER BY created_at LIMIT 1 -- Reutilizo el código inicial más antiguo
                """,  # Aquí termina la consulta SQL
            )  # Corro la búsqueda de invitaciones
            invitacion_admin = cursor.fetchone()  # Guardo si ya había una invitación inicial

            if invitacion_admin:  # Actualizo el código inicial que ya existía
                cursor.execute(  # Dejo el código fijo y sin vencimiento
                    """-- Aquí empieza la actualización SQL
                    UPDATE invitations -- Actualizo la invitación inicial
                    SET code_hash = ?, expires_at = ? -- Cambio el código y quito su vencimiento
                    WHERE code_hash = ? AND used_at IS NULL -- Solo cambio una invitación que siga sin usar
                    """,  # Aquí termina la instrucción SQL
                    (codigo_hash, vencimiento, invitacion_admin["code_hash"]),  # Mando los datos del código fijo
                )  # Corro la actualización
            else:  # Creo el código fijo si todavía no había invitación inicial
                cursor.execute(  # Guardo la nueva invitación de administradora
                    """-- Aquí empieza la instrucción SQL
                    INSERT INTO invitations -- Agrego la invitación inicial
                        (code_hash, role, created_at, expires_at) -- Pongo los datos que se guardarán
                    VALUES (?, 'admin', ?, ?) -- Marco que el código crea una cuenta administradora
                    """,  # Aquí termina la instrucción SQL
                    (codigo_hash, fecha.isoformat(timespec="seconds"), vencimiento),  # Mando el código y sus fechas
                )  # Corro el guardado de la invitación
            conexion.commit()  # Guardo los cambios en SQLite


@app.before_request  # Corro esta función antes de cada petición web
def cargar_usuario_sesion():  # Migra sesiones anteriores y carga la cuenta
    id_anterior = session.pop("user_id", None)
    if id_anterior is not None and not current_user.is_authenticated:
        usuario = cargar_usuario(id_anterior)
        if usuario is None:
            session.clear()
        else:
            login_user(usuario)

    g.usuario = current_user if current_user.is_authenticated else None


def token_formulario():  # Saco o creo el token que protege los formularios
    token = session.get("token_formulario")  # Busco el token actual de esta sesión
    if token is None:  # Lo creo solo si todavía no existe
        token = secrets.token_urlsafe(32)  # Genero un token aleatorio
        session["token_formulario"] = token  # Lo guardo para revisar el formulario
    return token  # Regresa el token a la plantilla


def revisar_token_formulario():  # Checo que el formulario vino de esta sesión
    token_esperado = session.get("token_formulario", "")  # Leo el token que quedó en la sesión
    token_recibido = request.form.get("token_formulario", "")  # Leo el token que mandó el formulario
    if not token_esperado or not hmac.compare_digest(token_esperado, token_recibido):  # No deja pasar tokens ausentes o incorrectos
        abort(400, description="La sesión del formulario venció. Intenta de nuevo.")  # Paro la petición si el token no sirve


@app.context_processor  # Comparte estos valores con todas las plantillas
def datos_plantillas():  # Preparo datos comunes para el HTML
    return {  # Regresa los valores que usarán las plantillas
        "token_formulario": token_formulario,  # Deja insertar el token de seguridad
        "usuario_actual": getattr(g, "usuario", None),  # Deja mostrar la cuenta actual
    }  # Aquí termina el contexto compartido


# Página principal
@app.route("/principal")  # Conecto esta ruta con la página principal
@app.route("/")  # También permite abrir la página en la raíz
def principal():  # Pongo la página de inicio
    return render_template("principal.html")  # Muestro la plantilla principal


@app.route("/croquis")  # Abre el croquis del deportivo
@app.route("/croquis/")  # También permite abrirlo con barra final
def croquis():  # Muestra el croquis y el mapa de ubicación
    return render_template("croquis.html")


@app.route("/registro-deporte", methods=["GET", "POST"])
def registro_deporte():  # Valido y guardo solicitudes para practicar un deporte
    deportes = (
        "Fútbol",
        "Basquetbol",
        "Atletismo",
        "Natación",
        "Kick-Boxing",
        "Gimnasia",
        "Wushu",
        "Taekwondo",
        "Kárate",
        "Lima Lama",
        "Box",
        "Tocho bandera",
        "Voleibol",
    )
    if request.method == "POST":
        revisar_token_formulario()
        nombre = request.form.get("nombre", "").strip()
        correo = request.form.get("correo", "").strip().lower()
        telefono = request.form.get("telefono", "").strip()
        edad_texto = request.form.get("edad", "").strip()
        deporte = request.form.get("deporte", "").strip()
        comentario = request.form.get("comentario", "").strip()
        digitos_telefono = re.sub(r"\D", "", telefono)

        if not nombre or len(nombre) > 100:
            flash("Escribe tu nombre (máximo 100 caracteres).", "error")
        elif len(correo) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo):
            flash("Escribe un correo electrónico válido.", "error")
        elif not re.fullmatch(r"[+\d\s()-]{10,20}", telefono) or not 10 <= len(digitos_telefono) <= 15:
            flash("Escribe un teléfono válido con lada.", "error")
        elif edad_texto and (not edad_texto.isdigit() or not 3 <= int(edad_texto) <= 120):
            flash("La edad debe estar entre 3 y 120 años.", "error")
        elif deporte not in deportes:
            flash("Selecciona un deporte de la lista.", "error")
        elif len(comentario) > 1000:
            flash("El comentario no puede tener más de 1000 caracteres.", "error")
        else:
            with closing(conectar_base_datos()) as conexion:
                cursor = conexion.cursor()
                cursor.execute(
                    """INSERT INTO registros
                       (user_id, nombre, correo, telefono, edad, deporte, comentario, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        g.usuario["id"] if g.usuario else None,
                        nombre,
                        correo,
                        telefono,
                        int(edad_texto) if edad_texto else None,
                        deporte,
                        comentario,
                        hora_actual().isoformat(timespec="seconds"),
                    ),
                )
                conexion.commit()
            flash("Tu solicitud de inscripción quedó registrada.", "exito")
            return redirect(url_for("registro_deporte"))

    return render_template("registro_deporte.html", deportes=deportes)


@app.route("/agendar-cita", methods=["GET", "POST"])
def agendar_cita():  # Valido y guardo solicitudes para agendar una cita
    if request.method == "POST":
        revisar_token_formulario()
        nombre = request.form.get("nombre", "").strip()
        correo = request.form.get("correo", "").strip().lower()
        telefono = request.form.get("telefono", "").strip()
        fecha = request.form.get("fecha", "").strip()
        hora = request.form.get("hora", "").strip()
        motivo = request.form.get("motivo", "").strip()
        digitos_telefono = re.sub(r"\D", "", telefono)

        try:
            fecha_cita = datetime.strptime(fecha, "%Y-%m-%d").date()
            hora_cita = datetime.strptime(hora, "%H:%M").time()
        except ValueError:
            fecha_cita = None
            hora_cita = None

        ahora = datetime.now()
        if not nombre or len(nombre) > 100:
            flash("Escribe tu nombre (máximo 100 caracteres).", "error")
        elif len(correo) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo):
            flash("Escribe un correo electrónico válido.", "error")
        elif not re.fullmatch(r"[+\d\s()-]{10,20}", telefono) or not 10 <= len(digitos_telefono) <= 15:
            flash("Escribe un teléfono válido con lada.", "error")
        elif fecha_cita is None or hora_cita is None:
            flash("Selecciona una fecha y hora válidas.", "error")
        elif fecha_cita < ahora.date() or (
            fecha_cita == ahora.date() and hora_cita <= ahora.time()
        ):
            flash("Elige una fecha y hora futuras.", "error")
        elif not motivo or len(motivo) > 500:
            flash("Escribe el motivo de la cita (máximo 500 caracteres).", "error")
        else:
            with closing(conectar_base_datos()) as conexion:
                cursor = conexion.cursor()
                cursor.execute(
                    """INSERT INTO agendacitas
                       (user_id, nombre, correo, telefono, fecha, hora, motivo, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        g.usuario["id"] if g.usuario else None,
                        nombre,
                        correo,
                        telefono,
                        fecha_cita.isoformat(),
                        hora_cita.strftime("%H:%M"),
                        motivo,
                        hora_actual().isoformat(timespec="seconds"),
                    ),
                )
                conexion.commit()
            flash("Tu solicitud de cita quedó registrada.", "exito")
            return redirect(url_for("agendar_cita"))

    return render_template(
        "agendar_cita.html",
        fecha_minima=datetime.now().date().isoformat(),
    )


@app.route("/ingles")
def redirigir_ingles():  # Llevo a la página bilingüe con la ruta principal
    return redirect(url_for("ingles_espanol"))


@app.route("/ingles/")
def ingles_espanol():  # Muestro la página con información en inglés y español
    return send_from_directory(CARPETA_INGLES, "in_es.html")


@app.route("/ingles/<path:nombre_archivo>")
def archivo_ingles(nombre_archivo):  # Sirvo los audios y archivos de la página bilingüe
    return send_from_directory(CARPETA_INGLES, nombre_archivo)


# Registro, inicio y cierre de sesión
@app.route("/admin/registro", methods=["GET", "POST"])  # Dejo abrir y enviar el formulario desde esta ruta
@app.route("/registro", methods=["GET", "POST"])  # También se puede usar esta ruta más corta
def registro():  # Aquí reviso y guardo las cuentas nuevas
    if g.usuario is not None:  # Checo si la persona ya inició sesión
        return redirect(url_for("perfil"))  # Así evito que una cuenta registrada vuelva al formulario
    if request.method == "GET":  # Checo si solo se está abriendo la página
        return render_template("registrarse.html")  # Muestro el formulario de registro

    revisar_token_formulario()  # Checo que el formulario pertenece a la sesión actual
    nombre = request.form.get("nombre", "").strip()  # Leo y limpio el nombre
    correo = request.form.get("correo", "").strip().lower()  # Leo el correo y lo dejo en minúsculas
    codigo_invitacion = request.form.get("codigo_invitacion", "").strip()  # Leo el código de invitación
    contrasena = request.form.get("contrasena", "")  # Leo la contraseña
    confirmar_contrasena = request.form.get("confirmar_contrasena", "")  # Leo la confirmación de contraseña

    if not nombre or len(nombre) > 80:  # No deja pasar nombres vacíos o muy largos
        return error_registro("Escribe un nombre de hasta 80 caracteres.")  # Muestro el error del nombre
    if (  # Aquí empieza la comprobación del formato del correo
        len(correo) > 254  # No deja pasar correos demasiado largos
        or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo)  # No deja pasar correos con formato incorrecto
    ):  # Aquí termina la condición del correo
        return error_registro("Escribe un correo electrónico válido.")  # Muestro el error del correo
    if len(contrasena) < 10 or len(contrasena) > 128:  # Pongo un límite para la contraseña
        return error_registro("La contraseña debe tener entre 10 y 128 caracteres.")  # Aviso el límite requerido
    if contrasena != confirmar_contrasena:  # Checo que ambas contraseñas coincidan
        return error_registro("Las contraseñas no coinciden.")  # Aviso que no coinciden
    if not codigo_invitacion:  # Checo que se haya escrito un código
        return error_registro("Escribe tu código de invitación.")  # Aviso que falta el código

    fecha = hora_actual()  # Guardo la hora actual para las fechas de la cuenta
    with closing(conectar_base_datos()) as conexion:  # Abro SQLite y se cierra al salir
        cursor = conexion.cursor()  # Armo el cursor para ejecutar las consultas
        cursor.execute("BEGIN IMMEDIATE")  # Bloqueo escrituras para evitar reutilizar un código a la vez
        cursor.execute(  # Busco una invitación que no se haya usado
            """-- Aquí empieza la consulta de invitaciones
            SELECT code_hash, role, expires_at -- Leo el código, el rol y cuándo vence
            FROM invitations -- Busco en la tabla de invitaciones
            WHERE code_hash = ? AND used_at IS NULL -- Solo tomo códigos que no se hayan usado
            """,  # Aquí termina la consulta
            (crear_hash_codigo(codigo_invitacion),),  # Comparo la huella, no el código original
        )  # Corro la consulta
        invitacion = cursor.fetchone()  # Guardo la invitación encontrada, si existe

        if (  # Aquí empieza la comprobación de vigencia del código
            invitacion is None  # No deja pasar códigos que no existen o ya se usaron
            or datetime.fromisoformat(invitacion["expires_at"]) <= fecha  # No deja pasar códigos vencidos
        ):  # Aquí termina la comprobación de vigencia
            conexion.rollback()  # Deshago los cambios de esta transacción
            return error_registro("El código no es válido, ya se usó o venció.")  # Muestro el motivo

        cursor.execute(  # Checo si el correo ya está registrado
            "SELECT 1 FROM users WHERE email = ?",  # Busco una cuenta con el mismo correo
            (correo,),  # Mando el correo como parámetro seguro
        )  # Corro la búsqueda del correo
        correo_existente = cursor.fetchone()  # Guardo si encontró una cuenta
        if correo_existente:  # Checo si el correo ya existe
            conexion.rollback()  # Deshago los cambios si el correo ya está ocupado
            return error_registro("Ya existe una cuenta con ese correo.")  # Muestro el error de correo duplicado

        hash_contrasena = generate_password_hash(contrasena)  # Protejo la contraseña antes de guardarla
        cursor.execute(  # Guardo la cuenta nueva en SQLite
            """-- Aquí empieza la inserción SQL
            INSERT INTO users (name, email, password_hash, role, created_at) -- Pongo las columnas de la cuenta
            VALUES (?, ?, ?, ?, ?) -- Deja que SQLite reciba los valores seguros
            """,  # Aquí termina la instrucción SQL
            (  # Preparo los valores que se guardarán
                nombre,  # Guardo el nombre
                correo,  # Guardo el correo
                hash_contrasena,  # Guardo el hash de la contraseña
                invitacion["role"],  # Uso el rol que viene en la invitación
                fecha.isoformat(timespec="seconds"),  # Guardo cuándo se creó la cuenta
            ),  # Aquí termina los valores de la cuenta
        )  # Corro la inserción de la cuenta
        id_usuario = cursor.lastrowid  # Saco el identificador de la cuenta creada
        cursor.execute(  # Marco la invitación como utilizada
            """-- Aquí empieza la actualización SQL
            UPDATE invitations -- Actualizo el registro de la invitación
            SET used_at = ?, used_by = ? -- Guardo cuándo y quién la usó
            WHERE code_hash = ? AND used_at IS NULL -- Así evito modificar códigos ya usados
            """,  # Aquí termina la instrucción SQL
            (  # Preparo los datos de uso de la invitación
                fecha.isoformat(timespec="seconds"),  # Guardo cuándo se utilizó
                id_usuario,  # Guardo qué cuenta se creó
                invitacion["code_hash"],  # Apunto a la invitación que se usó
            ),  # Aquí termina los datos de actualización
        )  # Corro la actualización de la invitación
        conexion.commit()  # Guardo la cuenta y la invitación usada juntas

    session.clear()  # Limpio la sesión para la cuenta nueva
    login_user(Usuario(id_usuario, nombre, correo, invitacion["role"]))
    flash("Se ha creado tu cuenta correctamente. Tu perfil ya está listo.", "exito")  # Confirma el registro exitoso
    return redirect(url_for("perfil"))  # Mando a la cuenta recién creada


@app.route("/iniciar-sesion", methods=["GET", "POST"])  # Dejo abrir y enviar el formulario de acceso
def iniciar_sesion():  # Aquí reviso el inicio de sesión
    if g.usuario is not None:  # Checo si ya hay una sesión activa
        return redirect(url_for("perfil"))  # Así evito volver al formulario tras iniciar sesión
    if request.method == "GET":  # Checo si se está abriendo el formulario
        return render_template("iniciar_sesion.html")  # Muestro el formulario de acceso

    revisar_token_formulario()  # Checo el token de seguridad del formulario
    correo = request.form.get("correo", "").strip().lower()  # Leo el correo y lo dejo en minúsculas
    contrasena = request.form.get("contrasena", "")  # Leo la contraseña
    with closing(conectar_base_datos()) as conexion:  # Abro SQLite y se cierra al salir
        cursor = conexion.cursor()  # Armo un cursor de consulta
        cursor.execute(  # Busco la cuenta que corresponde al correo
            """-- Aquí empieza la consulta SQL
            SELECT id, name, email, role, password_hash -- Leo la cuenta y su contraseña protegida
            FROM users -- Busco dentro de las cuentas registradas
            WHERE email = ? -- Busco el correo que se escribió
            """,  # Aquí termina la consulta SQL
            (correo,),  # Mando el correo como parámetro
        )  # Corro la consulta de cuenta
        usuario = cursor.fetchone()  # Guardo la cuenta encontrada, si existe

    if usuario is None or not check_password_hash(usuario["password_hash"], contrasena):  # Checo correo y contraseña
        flash("El correo o la contraseña no son correctos.", "error")  # Aviso que los datos no coinciden
        return render_template("iniciar_sesion.html"), 401  # Regreso al formulario con error HTTP 401

    session.clear()  # Borro datos viejos de la sesión
    login_user(
        Usuario(usuario["id"], usuario["name"], usuario["email"], usuario["role"])
    )
    return redirect(url_for("perfil"))  # Abro el perfil de la cuenta


@app.route("/cerrar-sesion", methods=["POST"])  # Deja cerrar la sesión mediante un formulario
def cerrar_sesion():  # Cierro la sesión activa
    if g.usuario is None:  # Checo que haya una persona conectada
        flash("Inicia sesión para continuar.", "error")  # Aviso que no hay sesión activa
        return redirect(url_for("iniciar_sesion"))  # Mando al formulario de acceso
    revisar_token_formulario()  # Protejo el cierre contra envíos ajenos a la sesión
    logout_user()
    session.clear()  # Borra los datos de autenticación
    flash("Se cerró tu sesión.", "exito")  # Confirma el cierre de sesión
    return redirect(url_for("principal"))  # Vuelve a la página principal


@app.route("/api/usuario-actual")  # Muestro quién inició sesión para el menú
def usuario_actual():  # Regresa si hay alguien conectado
    if g.usuario is None:  # Checo si no existe una sesión activa
        return jsonify(authenticated=False)  # Regresa que no hay una cuenta conectada
    return jsonify(  # Regresa los datos públicos de la cuenta actual
        authenticated=True,  # Pongo que sí inició sesión
        name=g.usuario["name"],  # Mando el nombre para mostrarlo en el menú
        role=g.usuario["role"],  # Mando el rol de la cuenta
    )  # Aquí termina la respuesta JSON


# Páginas de juego e información
@app.route("/memorama")  # Deja entrar al juego sin barra final
@app.route("/memorama/")  # Deja entrar al juego con barra final
def memorama():  # Sirve la página HTML del memorama
    return send_from_directory(CARPETA_MEMORAMA, "index.html")  # Mando el archivo principal del juego


@app.route("/memorama/<path:nombre_archivo>")  # Mando los archivos del juego, como CSS, JavaScript e imágenes
def archivo_memorama(nombre_archivo):  # Recibe el nombre del archivo solicitado
    return send_from_directory(CARPETA_MEMORAMA, nombre_archivo)  # Mando el archivo desde la carpeta del juego


@app.route("/saber-mas")  # Deja abrir Saber más sin barra final
@app.route("/saber-mas/")  # Deja abrir Saber más con barra final
def saber_mas():  # Sirve la página informativa
    return send_from_directory(CARPETA_SABER_MAS, "info.html")  # Mando el archivo de información


@app.route("/saber-mas/<path:nombre_archivo>")  # Mando los archivos que usa Saber más
def archivo_saber_mas(nombre_archivo):  # Recibe el nombre del recurso solicitado
    return send_from_directory(CARPETA_SABER_MAS, nombre_archivo)  # Mando el recurso desde su carpeta


@app.route("/perfil")  # Deja abrir el perfil sin barra final
@app.route("/perfil/")  # Deja abrir el perfil con barra final
def perfil():  # Muestro el perfil de la cuenta conectada
    if g.usuario is None:  # Checo si todavía no inició sesión
        with closing(conectar_base_datos()) as conexion:  # Abro SQLite y se cierra al salir
            cursor = conexion.cursor()  # Armo un cursor para buscar usuarios
            cursor.execute("SELECT 1 FROM users LIMIT 1")  # Checo si ya existe alguna cuenta
            hay_cuentas = cursor.fetchone()  # Guardo el resultado de la búsqueda

        if hay_cuentas is None:  # Checo si todavía no hay cuentas registradas
            flash(  # Preparo una indicación para la primera persona
                "Crea tu cuenta con el código de invitación para abrir tu perfil.",  # Le digo qué tiene que hacer
                "informacion",  # Marco el mensaje como informativo
            )  # Guardo el mensaje para la página siguiente
            return redirect(url_for("registro"))  # Mando al formulario de primera cuenta

        flash("Inicia sesión para ver tu perfil.", "error")  # Aviso que debe iniciar sesión
        return redirect(url_for("iniciar_sesion"))  # Mando al formulario de acceso

    return render_template("perfil.html", usuario=g.usuario)  # Muestro los datos de la cuenta actual


@app.route("/admin/invitaciones", methods=["GET", "POST"])  # Deja a la administradora emitir códigos
def invitaciones_admin():  # Muestro la página o genero una invitación nueva
    if g.usuario is None:  # Checo que haya una cuenta conectada
        flash("Inicia sesión para continuar.", "error")  # Aviso que hace falta iniciar sesión
        return redirect(url_for("iniciar_sesion"))  # Mando al formulario de acceso
    if g.usuario["role"] != "admin":  # Checo que la cuenta tenga permisos de administradora
        abort(403)  # No deja pasar el acceso de cuentas normales

    codigo_generado = None  # Al abrir la página todavía no muestro un código
    fecha_vencimiento = None  # El vencimiento aparece hasta generar un código

    if request.method == "POST":  # Checo si se envió el formulario para crear código
        revisar_token_formulario()  # Checo el token de seguridad del formulario
        codigo = crear_codigo_invitacion()  # Genero un código corto para una cuenta normal
        fecha = hora_actual()  # Saco la hora para registrar la invitación
        vencimiento = fecha + timedelta(days=7)  # Pongo el vencimiento dentro de siete días
        with closing(conectar_base_datos()) as conexion:  # Abro SQLite y se cierra al salir
            cursor = conexion.cursor()  # Armo un cursor para insertar la invitación
            cursor.execute(  # Guardo la invitación nueva
                """-- Aquí empieza la instrucción SQL
                INSERT INTO invitations -- Agrego una nueva invitación
                    (code_hash, role, created_by, created_at, expires_at) -- Pongo las columnas que guardará
                VALUES (?, 'user', ?, ?, ?) -- Pongo que el código crea una cuenta normal
                """,  # Aquí termina la instrucción SQL
                (  # Preparo los valores de la invitación
                    crear_hash_codigo(codigo),  # Guardo la huella, no el código visible
                    g.usuario["id"],  # Anoto qué administradora generó el código
                    fecha.isoformat(timespec="seconds"),  # Guardo la fecha de creación
                    vencimiento.isoformat(timespec="seconds"),  # Guardo la fecha de vencimiento
                ),  # Aquí termina los valores de la invitación
            )  # Corro la inserción
            conexion.commit()  # Guardo permanentemente la invitación
        codigo_generado = codigo  # Guardo el código para mostrarlo una sola vez
        fecha_vencimiento = vencimiento.strftime("%d/%m/%Y %H:%M UTC")  # Dejo la fecha en un formato fácil de leer

    return render_template(  # Muestro la página de invitaciones
        "invitaciones.html",  # Pongo cuál plantilla se mostrará
        codigo_generado=codigo_generado,  # Mando el código recién generado, si existe
        fecha_vencimiento=fecha_vencimiento,  # Mando su fecha de vencimiento, si existe
    )  # Aquí termina la respuesta de la página


iniciar_base_datos()  # Armo las tablas y, si hace falta, saco el primer código


if __name__ == "__main__": 
    app.run(debug=False)