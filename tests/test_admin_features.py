import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path

import app as modulo_aplicacion


class PruebasFuncionesAdministrativas(unittest.TestCase):  # Agrupo pruebas de rutas y funciones administrativas
    def setUp(self):
        # Aíslo cada prueba en una base y carpeta temporales.
        self.directorio_temporal = tempfile.TemporaryDirectory()
        self.ruta_base_datos_anterior = modulo_aplicacion.app.config["RUTA_BASE_DATOS"]
        self.carpeta_subidas_anterior = modulo_aplicacion.CARPETA_SUBIDAS
        self.modo_pruebas_anterior = modulo_aplicacion.app.config.get("TESTING", False)
        self.clave_secreta_anterior = modulo_aplicacion.app.config["SECRET_KEY"]
        self.csrf_habilitado_anterior = modulo_aplicacion.app.config.get("WTF_CSRF_ENABLED", True)
        modulo_aplicacion.app.config.update(
            RUTA_BASE_DATOS=str(Path(self.directorio_temporal.name) / "test.db"),
            SECRET_KEY="test-secret",
            TESTING=True,
            WTF_CSRF_ENABLED=False,
        )
        modulo_aplicacion.CARPETA_SUBIDAS = Path(self.directorio_temporal.name) / "uploads"
        modulo_aplicacion.CARPETA_SUBIDAS.mkdir()
        modulo_aplicacion.iniciar_base_datos()

        # Creo cuentas con permisos distintos para comprobar las restricciones.
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            cursor = conexion.cursor()
            cursor.execute(
                """INSERT INTO users (name, email, password_hash, role, created_at)
                   VALUES ('Admin', 'admin@example.test', 'unused', 'admin', ?)""",
                (datetime.now().isoformat(timespec="seconds"),),
            )
            self.id_administradora = cursor.lastrowid
            cursor.execute(
                """INSERT INTO users (name, email, password_hash, role, created_at)
                   VALUES ('Deportista', 'persona@example.test', 'unused', 'user', ?)""",
                (datetime.now().isoformat(timespec="seconds"),),
            )
            self.id_usuario = cursor.lastrowid
            cursor.execute(
                """INSERT INTO users (name, email, password_hash, role, created_at)
                   VALUES ('Otra persona', 'otra@example.test', 'unused', 'user', ?)""",
                (datetime.now().isoformat(timespec="seconds"),),
            )
            self.id_otra_persona = cursor.lastrowid
            conexion.commit()

    def tearDown(self):
        # Restauro la configuración compartida y elimino los archivos temporales.
        modulo_aplicacion.app.config.update(
            RUTA_BASE_DATOS=self.ruta_base_datos_anterior,
            TESTING=self.modo_pruebas_anterior,
            SECRET_KEY=self.clave_secreta_anterior,
            WTF_CSRF_ENABLED=self.csrf_habilitado_anterior,
        )
        modulo_aplicacion.CARPETA_SUBIDAS = self.carpeta_subidas_anterior
        self.directorio_temporal.cleanup()

    def cliente_para(self, usuario_id):
        # Creo un cliente de prueba con la sesión del usuario indicado.
        cliente = modulo_aplicacion.app.test_client()
        with cliente.session_transaction() as sesion:
            sesion["user_id"] = usuario_id
            sesion["token_formulario"] = "token-de-prueba"
        return cliente

    # Compruebo que la portada incluya la información práctica para visitantes.
    def test_pagina_principal_muestra_informacion_de_inscripcion_y_ubicacion(self):
        respuesta = modulo_aplicacion.app.test_client().get("/")

        self.assertEqual(respuesta.status_code, 200)
        for texto in (
            "Actividades e inscripciones",
            "primeros 10 días de cada mes",
            "Documentos habituales",
            "Calle Comalito",
            "5044-7448",
            "natación, atletismo, gimnasia y artes marciales",
        ):
            with self.subTest(texto=texto):
                self.assertIn(texto.encode("utf-8"), respuesta.data)
        self.assertIn(b"width: 1300%", respuesta.data)
        self.assertIn(b"height: clamp(220px, 56.25vw, 380px)", respuesta.data)
        contenido = respuesta.data.decode("utf-8")
        self.assertLess(contenido.index('id="comunidad"'), contenido.index('id="instalaciones"'))
        self.assertLess(contenido.index('id="instalaciones"'), contenido.index('id="eventos"'))
        self.assertIn(".fila-espacios:has(.tarjeta-espacio:nth-child(1):hover)", contenido)
        self.assertIn("transition: grid-template-columns 0.5s cubic-bezier(0.22, 1, 0.36, 1)", contenido)
        self.assertEqual(contenido.count('<div class="fila-espacios">'), 4)
        for imagen in (
            "alberca.jpg",
            "basket_gimnasio.jpg",
            "cancha_principal.jpg",
            "canchas_basket.jpg",
            "canchas_libres.jpg",
            "oficina.jpg",
            "pista_atletismo.jpg",
            "futbol_segunda.jpg",
            "fronton.jpg",
            "skate.jpg",
            "gimnasio_polivalente.jpg",
            "gimnasio_polivalente_interior.jpg",
            "gimnasio_duela.jpg",
        ):
            with self.subTest(imagen=imagen):
                self.assertIn(f"/static/{imagen}".encode("utf-8"), respuesta.data)

    def test_saber_mas_muestra_informacion_preventiva_antes_de_los_consejos(self):
        respuesta = modulo_aplicacion.app.test_client().get("/saber-mas/")
        self.addCleanup(respuesta.close)
        contenido = respuesta.data.decode("utf-8")

        self.assertEqual(respuesta.status_code, 200)
        posiciones = (
            contenido.index('id="drogas"'),
            contenido.index('id="informacion-prevencion"'),
            contenido.index('id="prevencion"'),
        )
        self.assertEqual(posiciones, tuple(sorted(posiciones)))
        self.assertEqual(contenido.count('<article class="tarjeta-dato">'), 6)
        for texto in (
            "El consumo puede afectar más de un área de tu vida",
            "memoria, la",
            "Cambios que merecen atención",
            "¿Sabías que…?",
            "No registró 60 minutos de actividad física moderada o intensa",
            "25–30",
            "3 de 10",
            "La cifra corresponde a Estados Unidos",
            "60 min+",
            "8–10 h",
            "el entorno social también influye",
            "https://www.who.int/news-room/fact-sheets/detail/physical-activity",
            "https://www.nimh.nih.gov/health/publications/espanol/el-cerebro-de-los-adolescentes-7-cosas",
            "https://www.cdc.gov/physical-activity-basics/guidelines/children.html",
            "https://www.cdc.gov/sleep/about/index.html",
            "El deporte puede ser parte del cuidado, pero no es un tratamiento.",
        ):
            with self.subTest(texto=texto):
                self.assertIn(texto, contenido)

    def test_saber_mas_muestra_guia_nutricional_debajo_de_las_rutinas(self):
        respuesta = modulo_aplicacion.app.test_client().get("/saber-mas/")
        self.addCleanup(respuesta.close)
        contenido = respuesta.data.decode("utf-8")

        self.assertEqual(respuesta.status_code, 200)
        self.assertLess(contenido.index('id="rutinas"'), contenido.index('id="alimentacion"'))
        self.assertEqual(contenido.count('<table class="tabla-nutricion">'), 2)
        for texto in (
            "Intercambios rápidos",
            "Requerimientos diarios estimados",
            "50 kg",
            "100 kg o más",
            "No está pensada para menores de edad.",
        ):
            with self.subTest(texto=texto):
                self.assertIn(texto, contenido)

    # Verifico que los formularios rechacen nombres, correos y teléfonos inválidos.
    def test_solicitudes_rechazan_nombres_con_numeros_gmail_incorrecto_y_telefonos_con_letras(self):
        cliente = modulo_aplicacion.app.test_client()
        manana = (datetime.now().date() + timedelta(days=1)).isoformat()
        formulario_deporte = cliente.get("/registro-deporte")
        formulario_cita = cliente.get("/agendar-cita")
        self.assertIn(b"data-no-numeros", formulario_deporte.data)
        self.assertIn(b"data-solo-digitos", formulario_deporte.data)
        self.assertIn(b"pattern=\"[^@]+@gmail[.]com\"", formulario_deporte.data)
        self.assertIn(b"data-no-numeros", formulario_cita.data)
        self.assertIn(b"data-solo-digitos", formulario_cita.data)

        solicitudes_invalidas = (
            (
                "/registro-deporte",
                {
                    "nombre": "Ana2 Pérez",
                    "correo": "ana@gmail.com",
                    "telefono": "5512345678",
                    "edad": "20",
                    "deporte": "Fútbol",
                },
                "sin números",
            ),
            (
                "/registro-deporte",
                {
                    "nombre": "Ana Pérez",
                    "correo": "ana@example.com",
                    "telefono": "5512345678",
                    "edad": "20",
                    "deporte": "Fútbol",
                },
                "@gmail.com",
            ),
            (
                "/registro-deporte",
                {
                    "nombre": "Ana Pérez",
                    "correo": "ana@gmail.com",
                    "telefono": "55ABC45678",
                    "edad": "20",
                    "deporte": "Fútbol",
                },
                "sin letras",
            ),
            (
                "/agendar-cita",
                {
                    "nombre": "Ana2 Pérez",
                    "correo": "ana@gmail.com",
                    "telefono": "5512345678",
                    "fecha": manana,
                    "hora": "12:00",
                    "motivo": "Información",
                },
                "sin números",
            ),
            (
                "/agendar-cita",
                {
                    "nombre": "Ana Pérez",
                    "correo": "ana@example.com",
                    "telefono": "5512345678",
                    "fecha": manana,
                    "hora": "12:00",
                    "motivo": "Información",
                },
                "@gmail.com",
            ),
            (
                "/agendar-cita",
                {
                    "nombre": "Ana Pérez",
                    "correo": "ana@gmail.com",
                    "telefono": "55ABC45678",
                    "fecha": manana,
                    "hora": "12:00",
                    "motivo": "Información",
                },
                "sin letras",
            ),
        )

        for ruta, datos, error_esperado in solicitudes_invalidas:
            with self.subTest(ruta=ruta, error=error_esperado):
                respuesta = cliente.post(ruta, data=datos)
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn(error_esperado.encode("utf-8"), respuesta.data)

        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            self.assertEqual(
                conexion.execute("SELECT COUNT(*) FROM registros").fetchone()[0],
                0,
            )
            self.assertEqual(
                conexion.execute("SELECT COUNT(*) FROM agendacitas").fetchone()[0],
                0,
            )

    # Confirmo que las inscripciones y citas válidas se guarden con sus datos.
    def test_solicitudes_validas_guardan_nombre_gmail_y_telefono(self):
        cliente = modulo_aplicacion.app.test_client()
        manana = (datetime.now().date() + timedelta(days=1)).isoformat()
        respuesta_deporte = cliente.post(
            "/registro-deporte",
            data={
                "nombre": "José Pérez",
                "correo": "jose.perez+deporte@gmail.com",
                "telefono": "5512345678",
                "edad": "20",
                "deporte": "Fútbol",
            },
        )
        respuesta_cita = cliente.post(
            "/agendar-cita",
            data={
                "nombre": "María López",
                "correo": "maria.lopez@gmail.com",
                "telefono": "525512345678",
                "fecha": manana,
                "hora": "12:00",
                "motivo": "Información",
            },
        )

        self.assertEqual(respuesta_deporte.status_code, 302)
        self.assertEqual(respuesta_cita.status_code, 302)
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            inscripcion = conexion.execute(
                "SELECT nombre, correo, telefono FROM registros"
            ).fetchone()
            cita = conexion.execute(
                "SELECT nombre, correo, telefono FROM agendacitas"
            ).fetchone()
        self.assertEqual(
            tuple(inscripcion),
            ("José Pérez", "jose.perez+deporte@gmail.com", "5512345678"),
        )
        self.assertEqual(
            tuple(cita),
            ("María López", "maria.lopez@gmail.com", "525512345678"),
        )

    # Compruebo la validación del nombre tanto al crear cuenta como al editar perfil.
    def test_registro_y_perfil_rechazan_nombres_con_numeros(self):
        cliente = modulo_aplicacion.app.test_client()
        datos_registro = {
            "nombre": "Ana2 Pérez",
            "correo": "ana@gmail.com",
            "codigo_invitacion": "codigo-prueba",
            "contrasena": "contrasena-segura",
            "confirmar_contrasena": "contrasena-segura",
        }
        respuesta_registro = cliente.post("/registro", data=datos_registro)
        self.assertEqual(respuesta_registro.status_code, 400)
        self.assertIn("sin números".encode("utf-8"), respuesta_registro.data)
        datos_registro["nombre"] = "Ana Pérez"
        datos_registro["correo"] = "ana@example.com"
        respuesta_correo = cliente.post("/registro", data=datos_registro)
        self.assertEqual(respuesta_correo.status_code, 400)
        self.assertIn("@gmail.com".encode("utf-8"), respuesta_correo.data)

        cliente_perfil = self.cliente_para(self.id_usuario)
        respuesta_perfil = cliente_perfil.post(
            "/perfil/editar",
            data={
                "token_formulario": "token-de-prueba",
                "nombre": "Deportista 2",
            },
        )
        self.assertEqual(respuesta_perfil.status_code, 302)
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            nombre_guardado = conexion.execute(
                "SELECT name FROM users WHERE id = ?",
                (self.id_usuario,),
            ).fetchone()["name"]
        self.assertEqual(nombre_guardado, "Deportista")

    # Verifico que la portada subida quede registrada y guardada en disco.
    def test_perfil_guarda_la_portada_con_su_variable_en_espanol(self):
        cliente = self.cliente_para(self.id_usuario)
        respuesta = cliente.post(
            "/perfil/editar",
            data={
                "token_formulario": "token-de-prueba",
                "nombre": "Deportista",
                "banner": (BytesIO(b"\x89PNG\r\n\x1a\n"), "portada.png"),
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(respuesta.status_code, 302)
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            portada_guardada = conexion.execute(
                "SELECT banner_image FROM users WHERE id = ?",
                (self.id_usuario,),
            ).fetchone()["banner_image"]
        self.assertIsNotNone(portada_guardada)
        self.assertTrue((modulo_aplicacion.CARPETA_SUBIDAS / portada_guardada).is_file())

    # Compruebo la protección CSRF, la validación y el guardado anónimo de reseñas.
    def test_resenas_solicitan_csrf_y_guardan_opiniones_anonimas(self):
        modulo_aplicacion.app.config["WTF_CSRF_ENABLED"] = True
        cliente = modulo_aplicacion.app.test_client()
        sin_token = cliente.post(
            "/resenas",
            data={"nombre": "", "opinion": "Me gustó mucho."},
        )
        self.assertEqual(sin_token.status_code, 400)

        formulario = cliente.get("/resenas")
        self.assertEqual(formulario.status_code, 200)
        self.assertIn(b"data-no-numeros=\"true\"", formulario.data)
        token = re.search(
            rb'name="token_formulario" type="hidden" value="([^"]+)"',
            formulario.data,
        )
        self.assertIsNotNone(token)
        token_formulario = token.group(1).decode()
        respuesta_nombre_invalido = cliente.post(
            "/resenas",
            data={
                "token_formulario": token_formulario,
                "nombre": "Persona3",
                "opinion": "Buena experiencia.",
            },
        )
        self.assertEqual(respuesta_nombre_invalido.status_code, 200)
        self.assertIn("sin números".encode("utf-8"), respuesta_nombre_invalido.data)

        for opinion_invalida, error_esperado in (
            ("   ", "Escribe tu opinión."),
            ("a" * 1001, "La opinión no puede superar los 1000 caracteres."),
        ):
            with self.subTest(opinion=opinion_invalida[:10]):
                respuesta_invalida = cliente.post(
                    "/resenas",
                    data={
                        "token_formulario": token_formulario,
                        "nombre": "",
                        "opinion": opinion_invalida,
                    },
                )
                self.assertEqual(respuesta_invalida.status_code, 200)
                self.assertIn(error_esperado.encode("utf-8"), respuesta_invalida.data)

        respuesta = cliente.post(
            "/resenas",
            data={
                "token_formulario": token_formulario,
                "nombre": "",
                "opinion": "Me gustó mucho.",
            },
            follow_redirects=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("Anónimo".encode("utf-8"), respuesta.data)
        self.assertIn("Me gustó mucho.".encode("utf-8"), respuesta.data)
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            resena = conexion.execute(
                "SELECT nombre, opinion FROM resenas"
            ).fetchone()
        self.assertEqual(resena["nombre"], "Anónimo")
        self.assertEqual(resena["opinion"], "Me gustó mucho.")

    # Verifico que solo una administradora pueda publicar y borrar eventos.
    def test_admin_publica_eventos_y_solo_admin_puede_administrarlos(self):
        cliente_admin = self.cliente_para(self.id_administradora)
        fecha = (datetime.now().date() + timedelta(days=3)).isoformat()
        respuesta = cliente_admin.post(
            "/admin/eventos",
            data={
                "token_formulario": "token-de-prueba",
                "titulo": "Torneo de prueba",
                "descripcion": "Inscripciones abiertas.",
                "fecha": fecha,
                "hora": "10:30",
                "lugar": "Cancha principal",
            },
            follow_redirects=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(b"Torneo de prueba", respuesta.data)
        self.assertIn(b"Inscripciones abiertas.", respuesta.data)
        perfil_admin = cliente_admin.get("/perfil")
        self.assertIn(b"/admin/eventos", perfil_admin.data)
        self.assertIn(b"/admin/solicitudes", perfil_admin.data)
        self.assertEqual(
            self.cliente_para(self.id_usuario).get("/admin/eventos").status_code,
            403,
        )
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            evento_id = conexion.execute(
                "SELECT id FROM eventos WHERE titulo = 'Torneo de prueba'"
            ).fetchone()["id"]
        cliente_admin.post(
            f"/admin/eventos/{evento_id}/eliminar",
            data={"token_formulario": "token-de-prueba"},
        )
        self.assertNotIn(b"Torneo de prueba", cliente_admin.get("/").data)

    def test_admin_publica_informacion_en_inicio_y_puede_eliminarla(self):
        cliente_admin = self.cliente_para(self.id_administradora)
        respuesta = cliente_admin.post(
            "/admin/informacion",
            data={
                "token_formulario": "token-de-prueba",
                "titulo_informacion": "Inscripciones de verano",
                "descripcion_informacion": "Consulta los requisitos en recepción.",
            },
            follow_redirects=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(b"Inscripciones de verano", respuesta.data)
        self.assertIn(b"Consulta los requisitos en recepci\xc3\xb3n.", cliente_admin.get("/").data)
        self.assertEqual(
            self.cliente_para(self.id_usuario).post(
                "/admin/informacion",
                data={
                    "token_formulario": "token-de-prueba",
                    "titulo_informacion": "Aviso no autorizado",
                    "descripcion_informacion": "No debe publicarse.",
                },
            ).status_code,
            403,
        )
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            aviso_id = conexion.execute(
                "SELECT id FROM avisos_informativos WHERE titulo = ?",
                ("Inscripciones de verano",),
            ).fetchone()["id"]
        cliente_admin.post(
            f"/admin/informacion/{aviso_id}/eliminar",
            data={"token_formulario": "token-de-prueba"},
        )
        self.assertNotIn(b"Inscripciones de verano", cliente_admin.get("/").data)

    # Compruebo que las respuestas administrativas aparezcan para quien solicitó.
    def test_admin_responde_solicitud_y_solicitante_la_ve_en_su_perfil(self):
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            cursor = conexion.cursor()
            cursor.execute(
                """INSERT INTO registros
                   (user_id, nombre, correo, telefono, deporte, created_at)
                   VALUES (?, 'Deportista', 'persona@example.test', '5551234567',
                           'Natación', ?)""",
                (self.id_usuario, datetime.now().isoformat(timespec="seconds")),
            )
            solicitud_id = cursor.lastrowid
            cursor.execute(
                """INSERT INTO agendacitas
                   (user_id, nombre, correo, telefono, fecha, hora, motivo, created_at)
                   VALUES (?, 'Deportista', 'persona@example.test', '5551234567',
                           ?, '11:00', 'Consulta de prueba', ?)""",
                (
                    self.id_usuario,
                    (datetime.now().date() + timedelta(days=1)).isoformat(),
                    datetime.now().isoformat(timespec="seconds"),
                ),
            )
            cita_id = cursor.lastrowid
            conexion.commit()

        cliente_admin = self.cliente_para(self.id_administradora)
        respuesta = cliente_admin.post(
            f"/admin/solicitudes/deporte/{solicitud_id}",
            data={
                "token_formulario": "token-de-prueba",
                "estado": "aprobada",
                "respuesta": "Trae tu comprobante de edad.",
            },
        )

        self.assertEqual(respuesta.status_code, 302)
        respuesta_cita = cliente_admin.post(
            f"/admin/solicitudes/cita/{cita_id}",
            data={
                "token_formulario": "token-de-prueba",
                "estado": "denegada",
                "respuesta": "Elige otro horario disponible.",
            },
        )
        self.assertEqual(respuesta_cita.status_code, 302)
        perfil = self.cliente_para(self.id_usuario).get("/perfil")
        self.assertEqual(perfil.status_code, 200)
        self.assertIn(b"Mis solicitudes", perfil.data)
        self.assertNotIn(b"Estado: Aprobada", perfil.data)
        self.assertIn(b"Trae tu comprobante de edad.", perfil.data)
        self.assertIn(b"Elige otro horario disponible.", perfil.data)
        perfil_admin = cliente_admin.get("/perfil")
        self.assertEqual(perfil_admin.status_code, 200)
        panel_solicitudes = cliente_admin.get("/admin/solicitudes")
        self.assertEqual(panel_solicitudes.status_code, 200)
        self.assertIn(b'<table class="tabla-deporte">', panel_solicitudes.data)
        self.assertIn(b'<table class="tabla-cita">', panel_solicitudes.data)
        self.assertIn(b"Inscripciones a deportes", panel_solicitudes.data)
        self.assertIn(b"Estado y respuesta", panel_solicitudes.data)
        self.assertIn(b"Abrir correo para enviar", panel_solicitudes.data)
        for campo in (
            "Nombre",
            "Correo",
            "Teléfono",
            "Deporte",
            "Edad",
            "Comentario",
            "Fecha solicitada",
            "Motivo",
            "Acción",
        ):
            with self.subTest(campo=campo):
                self.assertIn(campo.encode("utf-8"), panel_solicitudes.data)

        # Verifico que una cuenta normal no pueda eliminar una solicitud.
        respuesta_sin_permisos = self.cliente_para(self.id_usuario).post(
            f"/admin/solicitudes/deporte/{solicitud_id}/eliminar",
            data={"token_formulario": "token-de-prueba"},
        )
        self.assertEqual(respuesta_sin_permisos.status_code, 403)
        # Confirmo que la administración pueda borrar solicitudes de ambos tipos.
        cliente_admin.post(
            f"/admin/solicitudes/deporte/{solicitud_id}/eliminar",
            data={"token_formulario": "token-de-prueba"},
        )
        cliente_admin.post(
            f"/admin/solicitudes/cita/{cita_id}/eliminar",
            data={"token_formulario": "token-de-prueba"},
        )
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            cantidad_inscripciones = conexion.execute(
                "SELECT COUNT(*) FROM registros WHERE id = ?",
                (solicitud_id,),
            ).fetchone()[0]
            cantidad_citas = conexion.execute(
                "SELECT COUNT(*) FROM agendacitas WHERE id = ?",
                (cita_id,),
            ).fetchone()[0]
        self.assertEqual(cantidad_inscripciones, 0)
        self.assertEqual(cantidad_citas, 0)

    # Verifico que sin publicaciones se vean los videos deportivos de YouTube.
    def test_pagina_videos_no_muestra_publicaciones_que_no_se_han_subido(self):
        respuesta = modulo_aplicacion.app.test_client().get("/videos")

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data.count(b"youtube-nocookie.com/embed/"), 6)
        self.assertIn("Todavía no hay fotos o videos publicados".encode("utf-8"), respuesta.data)
        self.assertNotIn(b"/subidas/", respuesta.data)

    # Verifico que la página multimedia muestre deportes variados y medios publicados.
    def test_pagina_videos_muestra_fotos_y_videos_de_la_comunidad(self):
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            conexion.executemany(
                """INSERT INTO publicaciones
                   (user_id, descripcion, media_filename, media_type, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    (
                        self.id_usuario,
                        "Foto de prueba",
                        "foto-prueba.jpg",
                        "imagen",
                        "2026-12-06T10:00:00",
                    ),
                    (
                        self.id_usuario,
                        "Video de prueba",
                        "video-prueba.mp4",
                        "video",
                        "2026-12-06T09:00:00",
                    ),
                    (
                        self.id_usuario,
                        "Publicación solo de texto",
                        None,
                        None,
                        "2026-12-06T08:00:00",
                    ),
                ),
            )
            conexion.commit()

        respuesta = modulo_aplicacion.app.test_client().get("/videos")

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(b"/subidas/foto-prueba.jpg", respuesta.data)
        self.assertIn(b"/subidas/video-prueba.mp4", respuesta.data)
        self.assertIn(b"Foto de prueba", respuesta.data)
        self.assertIn(b"Video de prueba", respuesta.data)
        self.assertNotIn(b"Publicaci\xc3\xb3n solo de texto", respuesta.data)
        self.assertEqual(respuesta.data.count(b"youtube-nocookie.com/embed/"), 6)
        for id_video in (
            b"RGwmITNn0VI",
            b"_wnMXlLKU38",
            b"h7fiIfzfcfU",
            b"rKDuO9cUuaE",
            b"w14hPxq7CRI",
            b"t7pJp6Z0yhU",
        ):
            with self.subTest(id_video=id_video):
                self.assertIn(id_video, respuesta.data)
        for deporte in (b"nataci\xc3\xb3n", b"F\xc3\xbatbol", b"B\xc3\xa1squetbol"):
            with self.subTest(deporte=deporte):
                self.assertIn(deporte, respuesta.data)

    # Compruebo que visitantes puedan comentar videos y que el contenido se escape al mostrarse.
    def test_visitantes_pueden_comentar_videos_con_csrf_y_sin_comentar_fotos(self):
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            cursor = conexion.cursor()
            cursor.executemany(
                """INSERT INTO publicaciones
                   (user_id, descripcion, media_filename, media_type, created_at)
                   VALUES (?, '', ?, ?, ?)""",
                (
                    (
                        self.id_usuario,
                        "video-comentarios.mp4",
                        "video",
                        "2026-12-06T09:00:00",
                    ),
                    (
                        self.id_usuario,
                        "foto-sin-comentarios.jpg",
                        "imagen",
                        "2026-12-06T08:00:00",
                    ),
                ),
            )
            conexion.commit()

        modulo_aplicacion.app.config["WTF_CSRF_ENABLED"] = True
        cliente = modulo_aplicacion.app.test_client()
        sin_token = cliente.post(
            "/videos/publicaciones/1/comentarios",
            data={"nombre": "Visitante", "comentario": "Buen partido."},
        )
        self.assertEqual(sin_token.status_code, 400)

        pagina = cliente.get("/videos")
        token = re.search(
            rb'name="token_formulario" value="([^"]+)"',
            pagina.data,
        )
        self.assertIsNotNone(token)
        token_formulario = token.group(1).decode()
        respuesta = cliente.post(
            "/videos/publicaciones/1/comentarios",
            data={
                "token_formulario": token_formulario,
                "nombre": "Visitante",
                "comentario": "<script>alert('x')</script>",
            },
            follow_redirects=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(b"Visitante", respuesta.data)
        self.assertIn(b"&lt;script&gt;alert(&#39;x&#39;)&lt;/script&gt;", respuesta.data)
        self.assertNotIn(b"<script>alert('x')</script>", respuesta.data)
        self.assertEqual(respuesta.data.count(b'name="nombre"'), 1)
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            comentario = conexion.execute(
                "SELECT nombre, comentario FROM comentarios_videos"
            ).fetchone()
        self.assertEqual(comentario["nombre"], "Visitante")
        self.assertEqual(comentario["comentario"], "<script>alert('x')</script>")

    # Compruebo los límites del comentario y que el borrado del video elimine sus comentarios.
    def test_comentarios_validan_campos_y_se_eliminan_con_el_video(self):
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            cursor = conexion.cursor()
            cursor.execute(
                """INSERT INTO publicaciones
                   (user_id, descripcion, media_filename, media_type, created_at)
                   VALUES (?, '', 'video-cascada.mp4', 'video', ?)""",
                (self.id_usuario, datetime.now().isoformat(timespec="seconds")),
            )
            publicacion_id = cursor.lastrowid
            cursor.execute(
                """INSERT INTO publicaciones
                   (user_id, descripcion, media_filename, media_type, created_at)
                   VALUES (?, '', 'foto-no-comentable.jpg', 'imagen', ?)""",
                (self.id_usuario, datetime.now().isoformat(timespec="seconds")),
            )
            foto_id = cursor.lastrowid
            conexion.commit()

        cliente = modulo_aplicacion.app.test_client()
        for datos in (
            {"nombre": "Visitante", "comentario": "   "},
            {"nombre": "Visitante", "comentario": "a" * 1001},
            {"nombre": "Visitante2", "comentario": "Comentario"},
            {"nombre": "", "comentario": "Comentario"},
        ):
            with self.subTest(datos=datos):
                cliente.post(
                    f"/videos/publicaciones/{publicacion_id}/comentarios",
                    data=datos,
                )
        self.assertEqual(
            cliente.post(
                f"/videos/publicaciones/{foto_id}/comentarios",
                data={"nombre": "Visitante", "comentario": "No corresponde."},
            ).status_code,
            404,
        )
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            self.assertEqual(
                conexion.execute("SELECT COUNT(*) FROM comentarios_videos").fetchone()[0],
                0,
            )

        cliente_dueno = self.cliente_para(self.id_usuario)
        cliente_dueno.post(
            f"/videos/publicaciones/{publicacion_id}/comentarios",
            data={
                "token_formulario": "token-de-prueba",
                "nombre": "Visitante",
                "comentario": "Comentario persistido.",
            },
        )
        cliente_dueno.post(
            f"/perfil/publicaciones/{publicacion_id}/eliminar",
            data={"token_formulario": "token-de-prueba"},
        )
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            self.assertEqual(
                conexion.execute("SELECT COUNT(*) FROM comentarios_videos").fetchone()[0],
                0,
            )

    # Compruebo que otra cuenta normal no borre la publicación y que el dueño sí pueda.
    def test_publicacion_solo_la_puede_eliminar_su_dueno_y_se_borra_su_video(self):
        nombre_archivo = "video-prueba.mp4"
        ruta_archivo = modulo_aplicacion.CARPETA_SUBIDAS / nombre_archivo
        ruta_archivo.write_bytes(b"contenido de prueba")
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            cursor = conexion.cursor()
            cursor.execute(
                """INSERT INTO publicaciones
                   (user_id, descripcion, media_filename, media_type, created_at)
                   VALUES (?, 'video de prueba único', ?, 'video', ?)""",
                (
                    self.id_usuario,
                    nombre_archivo,
                    datetime.now().isoformat(timespec="seconds"),
                ),
            )
            publicacion_id = cursor.lastrowid
            conexion.commit()

        cliente_dueno = self.cliente_para(self.id_usuario)
        perfil_dueno = cliente_dueno.get("/perfil")
        self.assertEqual(perfil_dueno.status_code, 200)
        self.assertIn(b"Eliminar", perfil_dueno.data)

        cliente_otra_persona = self.cliente_para(self.id_otra_persona)
        respuesta_ajena = cliente_otra_persona.post(
            f"/perfil/publicaciones/{publicacion_id}/eliminar",
            data={"token_formulario": "token-de-prueba"},
        )
        self.assertEqual(respuesta_ajena.status_code, 302)
        self.assertTrue(ruta_archivo.exists())

        respuesta_dueno = cliente_dueno.post(
            f"/perfil/publicaciones/{publicacion_id}/eliminar",
            data={"token_formulario": "token-de-prueba"},
        )
        self.assertEqual(respuesta_dueno.status_code, 302)
        self.assertFalse(ruta_archivo.exists())
        self.assertNotIn(
            b"video de prueba \xc3\xbanico",
            self.cliente_para(self.id_administradora).get("/videos").data,
        )

    # Verifico que administración pueda moderar y borrar medios de otras cuentas.
    def test_admin_puede_borrar_publicacion_ajena_desde_videos(self):
        nombre_archivo = "video-moderado.mp4"
        ruta_archivo = modulo_aplicacion.CARPETA_SUBIDAS / nombre_archivo
        ruta_archivo.write_bytes(b"contenido de prueba")
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            cursor = conexion.cursor()
            cursor.execute(
                """INSERT INTO publicaciones
                   (user_id, descripcion, media_filename, media_type, created_at)
                   VALUES (?, 'video para moderar', ?, 'video', ?)""",
                (
                    self.id_usuario,
                    nombre_archivo,
                    datetime.now().isoformat(timespec="seconds"),
                ),
            )
            publicacion_id = cursor.lastrowid
            conexion.commit()

        cliente_admin = self.cliente_para(self.id_administradora)
        pagina_videos = cliente_admin.get("/videos")
        self.assertEqual(pagina_videos.status_code, 200)
        self.assertIn(b"Eliminar publicaci\xc3\xb3n", pagina_videos.data)

        respuesta = cliente_admin.post(
            f"/perfil/publicaciones/{publicacion_id}/eliminar",
            data={"token_formulario": "token-de-prueba", "origen": "videos"},
        )

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta.headers["Location"], "/videos")
        self.assertFalse(ruta_archivo.exists())
        self.assertNotIn(b"video para moderar", cliente_admin.get("/videos").data)
        with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
            self.assertIsNone(
                conexion.execute(
                    "SELECT id FROM publicaciones WHERE id = ?",
                    (publicacion_id,),
                ).fetchone()
            )

    # Verifico que la inicialización agregue columnas a bases de datos antiguas.
    def test_iniciar_base_datos_migra_solicitudes_existentes(self):
        ruta_original = modulo_aplicacion.app.config["RUTA_BASE_DATOS"]
        ruta_migracion = Path(self.directorio_temporal.name) / "base-antigua.db"
        with closing(sqlite3.connect(ruta_migracion)) as conexion:
            conexion.executescript(
                """CREATE TABLE registros (
                       id INTEGER PRIMARY KEY,
                       user_id INTEGER,
                       nombre TEXT NOT NULL,
                       correo TEXT NOT NULL,
                       telefono TEXT NOT NULL,
                       edad INTEGER,
                       deporte TEXT NOT NULL,
                       comentario TEXT NOT NULL DEFAULT '',
                       created_at TEXT NOT NULL
                   );
                   CREATE TABLE agendacitas (
                       id INTEGER PRIMARY KEY,
                       user_id INTEGER,
                       nombre TEXT NOT NULL,
                       correo TEXT NOT NULL,
                       telefono TEXT NOT NULL,
                       fecha TEXT NOT NULL,
                       hora TEXT NOT NULL,
                       motivo TEXT NOT NULL,
                       created_at TEXT NOT NULL
                   );"""
            )
            conexion.commit()

        modulo_aplicacion.app.config["RUTA_BASE_DATOS"] = str(ruta_migracion)
        modulo_aplicacion.iniciar_base_datos()
        try:
            with closing(modulo_aplicacion.conectar_base_datos()) as conexion:
                for tabla in ("registros", "agendacitas"):
                    columnas = {
                        fila["name"]
                        for fila in conexion.execute(f"PRAGMA table_info({tabla})")
                    }
                    self.assertIn("estado", columnas)
                    self.assertIn("respuesta", columnas)
        finally:
            modulo_aplicacion.app.config["RUTA_BASE_DATOS"] = ruta_original


if __name__ == "__main__":
    unittest.main()
