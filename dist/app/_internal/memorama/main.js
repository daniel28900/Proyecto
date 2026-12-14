// Guardo el estado de las tarjetas y la partida
let cantidadTarjetasDestapadas = 0;
let primeraTarjeta = null;
let segundaTarjeta = null;
let imagenPrimeraTarjeta = null;
let imagenSegundaTarjeta = null;
let cantidadMovimientos = 0;
let cantidadAciertos = 0;
let temporizadorIniciado = false;
let segundosRestantes = 60;
const duracionInicialSegundos = 60;
let identificadorIntervaloTiempo = null;
let identificadorVolteo = null;
let entradaBloqueada = false;
let juegoTerminado = false;

// Preparo los sonidos que usa el juego
const sonidoClic = new Audio('/memorama/sounds/click.wav');
const sonidoAcierto = new Audio('/memorama/sounds/correcto.wav');
const sonidoError = new Audio('/memorama/sounds/error.wav');
const sonidoDerrota = new Audio('/memorama/sounds/perdedor.wav');
let sonidosHabilitados = false;

// Activo los sonidos después de la primera interacción
function habilitarSonidos() {
    sonidosHabilitados = true;
    document.removeEventListener('pointerdown', habilitarSonidos);
    document.removeEventListener('click', habilitarSonidos);
}

document.addEventListener('pointerdown', habilitarSonidos, { once: true });
document.addEventListener('click', habilitarSonidos, { once: true });

function reproducirSonido(sonidoOriginal) {
    if (!sonidosHabilitados) return;

    try {
        // Creo una copia para no interrumpir otros sonidos
        const sonido = sonidoOriginal.cloneNode();
        sonido.currentTime = 0;
        sonido.play().catch(() => {});
    } catch (error) {
        console.log('No se pudo reproducir el audio:', error);
    }
}

// Guardo los elementos donde se muestran los resultados
const elementoMovimientos = document.getElementById("movimientos");
const elementoAciertos = document.getElementById("aciertos");
const elementoTiempo = document.getElementById("tiempo");
const botonReiniciar = document.getElementById("reiniciar");

// Pongo cada imagen dos veces para crear las parejas
let imagenesDeTarjetas = [
    "artes-marciales.png", "artes-marciales.png",
    "baloncesto.png", "baloncesto.png",
    "bandera-de-acabado.png", "bandera-de-acabado.png",
    "guante-de-boxeo.png", "guante-de-boxeo.png",
    "natacion.png", "natacion.png",
    "pelota-de-futbol.png", "pelota-de-futbol.png",
    "podio.png", "podio.png",
    "voleibol.png", "voleibol.png"
];

function mezclarImagenes() {
    imagenesDeTarjetas = [...imagenesDeTarjetas].sort(() => { return Math.random() - 0.5 });
}

// Mezclo las tarjetas antes de empezar
mezclarImagenes();
console.log(imagenesDeTarjetas);

// Inicio el contador y bloqueo el tablero cuando se acaba el tiempo
function contarTiempo() {
    if (identificadorIntervaloTiempo !== null) {
        clearInterval(identificadorIntervaloTiempo);
    }

    identificadorIntervaloTiempo = setInterval(() => {
        segundosRestantes--;
        elementoTiempo.innerHTML = `Tiempo: ${segundosRestantes} segundos`;

        if (segundosRestantes <= 0) {
            clearInterval(identificadorIntervaloTiempo);
            identificadorIntervaloTiempo = null;
            juegoTerminado = true;
            bloquearTarjetas();
            reproducirSonido(sonidoDerrota);
        }
    }, 1000);
}

function reiniciarJuego() {
    clearInterval(identificadorIntervaloTiempo);
    identificadorIntervaloTiempo = null;
    clearTimeout(identificadorVolteo);
    identificadorVolteo = null;

    cantidadTarjetasDestapadas = 0;
    primeraTarjeta = null;
    segundaTarjeta = null;
    imagenPrimeraTarjeta = null;
    imagenSegundaTarjeta = null;
    cantidadMovimientos = 0;
    cantidadAciertos = 0;
    temporizadorIniciado = false;
    segundosRestantes = duracionInicialSegundos;
    entradaBloqueada = false;
    juegoTerminado = false;

    mezclarImagenes();
    elementoMovimientos.innerHTML = "Movimientos: 0";
    elementoAciertos.innerHTML = "Aciertos: 0";
    elementoTiempo.innerHTML = `Tiempo: ${duracionInicialSegundos} segundos`;

    for (let indiceTarjeta = 0; indiceTarjeta <= 15; indiceTarjeta++) {
        const botonTarjeta = document.getElementById(`btn${indiceTarjeta}`);
        botonTarjeta.innerHTML = " ";
        botonTarjeta.disabled = false;
    }
}

// Reinicio la partida cuando se presiona el botón
botonReiniciar.addEventListener("click", reiniciarJuego);

// Muestro todas las tarjetas y las bloqueo al terminar el tiempo
function bloquearTarjetas() {
    entradaBloqueada = true;
    for (let indiceTarjeta = 0; indiceTarjeta <= 15; indiceTarjeta++) {
        const botonBloqueado = document.getElementById(`btn${indiceTarjeta}`);
        botonBloqueado.innerHTML = `<img src="/memorama/images/${imagenesDeTarjetas[indiceTarjeta]}" alt="">`;
        reproducirSonido(sonidoClic);
        botonBloqueado.disabled = true;
    }
}

// Volteo una tarjeta y reviso si forma pareja
function destapar(indiceTarjeta) {
    if (entradaBloqueada || juegoTerminado) return;

    sonidosHabilitados = true;
    reproducirSonido(sonidoClic);

    if (temporizadorIniciado === false) {
        contarTiempo();
        temporizadorIniciado = true;
    }

    if (cantidadTarjetasDestapadas === 0) {
        primeraTarjeta = document.getElementById(`btn${indiceTarjeta}`);
        imagenPrimeraTarjeta = imagenesDeTarjetas[indiceTarjeta];
        primeraTarjeta.innerHTML = `<img src="/memorama/images/${imagenPrimeraTarjeta}" alt="">`;
        primeraTarjeta.disabled = true;
        cantidadTarjetasDestapadas = 1;
    } else if (cantidadTarjetasDestapadas === 1) {
        if (primeraTarjeta === document.getElementById(`btn${indiceTarjeta}`)) {
            return;
        }

        segundaTarjeta = document.getElementById(`btn${indiceTarjeta}`);
        imagenSegundaTarjeta = imagenesDeTarjetas[indiceTarjeta];
        segundaTarjeta.innerHTML = `<img src="/memorama/images/${imagenSegundaTarjeta}" alt="">`;
        segundaTarjeta.disabled = true;

        cantidadMovimientos++;
        elementoMovimientos.innerHTML = `Movimientos: ${cantidadMovimientos}`;

        if (imagenPrimeraTarjeta === imagenSegundaTarjeta) {
            cantidadTarjetasDestapadas = 0;
            cantidadAciertos++;
            elementoAciertos.innerHTML = `Aciertos: ${cantidadAciertos}`;
            reproducirSonido(sonidoAcierto);

            if (cantidadAciertos === 8) {
                clearInterval(identificadorIntervaloTiempo);
                identificadorIntervaloTiempo = null;
                juegoTerminado = true;
                elementoAciertos.innerHTML = `Aciertos: ${cantidadAciertos} 😎`;
                elementoTiempo.innerHTML = `Excelente, solo tardaste ${duracionInicialSegundos - segundosRestantes} segundos`;
                elementoMovimientos.innerHTML = `Movimientos: ${cantidadMovimientos} 😎`;
            }

        } else {
            reproducirSonido(sonidoError);
            entradaBloqueada = true;
            identificadorVolteo = setTimeout(() => {
                if (!juegoTerminado) {
                    primeraTarjeta.innerHTML = " ";
                    segundaTarjeta.innerHTML = " ";
                    primeraTarjeta.disabled = false;
                    segundaTarjeta.disabled = false;
                    entradaBloqueada = false;
                }
                primeraTarjeta = null;
                segundaTarjeta = null;
                imagenPrimeraTarjeta = null;
                imagenSegundaTarjeta = null;
                cantidadTarjetasDestapadas = 0;
                identificadorVolteo = null;
            }, 2000);
        }
    }
}
