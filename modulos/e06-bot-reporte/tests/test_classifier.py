"""Pruebas unitarias para el clasificador léxico de 12 delitos y protocolo ético VFS."""

import pytest
from services.classifier_service import clasificar_incidente, obtener_mensaje_protocolo_vfs

CASOS_CLASIFICACION = [
    # RTR - Robo a transeúnte (4 casos)
    ("Me asaltaron caminando por la calle y me quitaron el celular", "RTR"),
    ("Un sujeto con navaja arrebató la cartera a un peatón", "RTR"),
    ("Asalto a transeúnte frente al parque, se llevaron mi mochila", "RTR"),
    ("Me quitaron el bolso mientras iba caminando por la banqueta", "RTR"),
    # RCH - Robo a casa habitación (4 casos)
    ("Forzaron la chapa de mi casa y entraron a robar aparatos", "RCH"),
    ("Se metieron al patio de mi domicilio durante la madrugada", "RCH"),
    ("Rompieron la ventana de la vivienda para robar en la habitación", "RCH"),
    ("Entraron a robar a la cochera de nuestra casa", "RCH"),
    # RVE - Robo de vehículo (4 casos)
    ("Se robaron mi auto que estaba estacionado afuera", "RVE"),
    ("Me robaron la motocicleta afuera del trabajo", "RVE"),
    ("Hurtaron una camioneta blanca en esta calle", "RVE"),
    ("Desapareció mi carro estacionado frente a la plaza", "RVE"),
    # RAP - Robo de autopartes (4 casos)
    ("Le dieron cristalazo a mi coche y robaron el estéreo", "RAP"),
    ("Se robaron las cuatro llantas y rines de mi vehículo", "RAP"),
    ("Abrieron el cofre para llevarse la batería y el catalizador", "RAP"),
    ("Arrancaron los espejos laterales de varios autos", "RAP"),
    # RNE - Robo a negocio (4 casos)
    ("Asaltaron la tienda de abarrotes y vaciaron la caja registradora", "RNE"),
    ("Entraron a robar a una farmacia amenazando a los empleados", "RNE"),
    ("Robo en un local comercial de electrónica", "RNE"),
    ("Asalto con violencia en un Oxxo de la esquina", "RNE"),
    # RTP - Robo en transporte público (3 casos)
    ("Me robaron la cartera bajando del camión urbano", "RTP"),
    ("Asaltaron a los pasajeros dentro de la ruta de transporte público", "RTP"),
    ("Robo dentro de un taxi al llegar al destino", "RTP"),
    # LES - Lesiones (3 casos)
    ("Hubo una riña fuerte y golpearon a un joven, está herido", "LES"),
    ("Agresión física en la esquina, hay una persona lesionada con sangre", "LES"),
    ("Pelea campal entre varios sujetos dejando heridos", "LES"),
    # DAN - Daño en propiedad ajena (3 casos)
    ("Hicieron grafiti y vandalismo en la fachada del edificio", "DAN"),
    ("Rompieron vidrios rotos del local y causaron destrozos", "DAN"),
    ("Quemaron contenedores y rayaron varios portones", "DAN"),
    # FRA - Fraude / Extorsión (3 casos)
    ("Recibí una llamada de extorsión pidiendo un depósito urgente", "FRA"),
    ("Intento de secuestro virtual por amenaza telefónica", "FRA"),
    ("Estafa mediante engaño con transferencia bancaria", "FRA"),
    # ACO - Acoso (3 casos)
    ("Un hombre viene siguiendo a varias estudiantes con acoso", "ACO"),
    ("Situación de hostigamiento e intimidación constante en la cuadra", "ACO"),
    ("Un sujeto en moto viene persiguiendo a transeúntes", "ACO"),
    # SOS - Actividad sospechosa (3 casos)
    ("Vehículo sin placas merodeando las casas desde hace horas", "SOS"),
    ("Sujetos extraños vigilando los domicilios y tomando fotos", "SOS"),
    ("Auto sospechoso dando vueltas lentas toda la noche", "SOS"),
    # VFS - Violencia familiar o sexual (4 casos)
    ("Caso grave de violencia familiar y golpes en casa por su pareja", "VFS"),
    ("Reporte de violencia doméstica hacia una mujer en el departamento", "VFS"),
    ("Denuncia por agresión sexual y tocamientos en vía pública", "VFS"),
    ("Situación de abuso sexual contra menor en domicilio", "VFS"),
]


@pytest.mark.parametrize("descripcion,clave_esperada", CASOS_CLASIFICACION)
def test_clasificacion_12_categorias(descripcion: str, clave_esperada: str) -> None:
    """Verifica que las 42 descripciones se clasifiquen correctamente."""
    resultado = clasificar_incidente(descripcion)
    assert resultado["clave"] == clave_esperada


def test_protocolo_etico_vfs() -> None:
    """Verifica que VFS marque publicable_mapa=False y provea líneas de ayuda."""
    res = clasificar_incidente("Violencia familiar grave en el domicilio con agresiones de pareja")
    assert res["clave"] == "VFS"
    assert res["es_vfs"] is True
    assert res["publicable_mapa"] is False

    mensaje_vfs = obtener_mensaje_protocolo_vfs()
    assert "911" in mensaje_vfs
    assert "089" in mensaje_vfs
