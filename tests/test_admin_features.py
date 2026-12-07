import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

import app as modulo_aplicacion


class PruebasFuncionesAdministrativas(unittest.TestCase):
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
        cliente = modulo_aplicacion.app.test_client()
        with cliente.session_transaction() as sesion:
            sesion["user_id"] = usuario_id
            sesion["token_formulario"] = "token-de-prueba"
        return cliente

    def test_pagina_principal_muestra_informacion_de_inscripcion_y_ubicacion(self):
        respuesta = modulo_aplicacion.app.test_client().get("/")

        self.assertEqual(respuesta.status_code, 200)
        for texto in (
            "Actividades e inscripciones",
            "primeros 10 días de cada mes",
            "Documentos habituales",
            "Calle Comalito",
            "5044-7448",
        ):
            with self.subTest(texto=texto):
                self.assertIn(texto.encode("utf-8"), respuesta.data)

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
        token = re.search(
            rb'name="token_formulario" type="hidden" value="([^"]+)"',
            formulario.data,
        )
        self.assertIsNotNone(token)
        token_formulario = token.group(1).decode()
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
        self.assertIn(b"<table>", panel_solicitudes.data)
        self.assertIn(b"Inscripciones a deportes", panel_solicitudes.data)
        self.assertIn(b"Estado y respuesta", panel_solicitudes.data)
        self.assertIn(b"Abrir correo para enviar", panel_solicitudes.data)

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

        cliente_admin = self.cliente_para(self.id_administradora)
        respuesta_ajena = cliente_admin.post(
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
