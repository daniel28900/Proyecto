// Guardo el estado de las tarjetas y la partida
let tarjetasDestapadas = 0;
let tarjeta1 = null;
let tarjeta2 = null;
let primerResultado = null;
let segundoResultado = null;
let movimientos = 0;
let aciertos = 0;
let temorizador = false;
let timer = 60;
let timerInicial = 60;
let tiempoRegresivoId = null;

// Preparo los sonidos que usa el juego
let clickAudio = new Audio('/memorama/sounds/click.wav');
let correctoAudio = new Audio('/memorama/sounds/correcto.wav');
let errorAudio = new Audio('/memorama/sounds/error.wav');
let perdedorAudio = new Audio('/memorama/sounds/perdedor.wav');
let sonidosHabilitados = false;

// Activo los sonidos después de la primera interacción
function habilitarSonidos() {
    sonidosHabilitados = true;
    document.removeEventListener('pointerdown', habilitarSonidos);
    document.removeEventListener('click', habilitarSonidos);
}

document.addEventListener('pointerdown', habilitarSonidos, { once: true });
document.addEventListener('click', habilitarSonidos, { once: true });

function reproducirSonido(audio) {
    if (!sonidosHabilitados) return;

    try {
        // Creo una copia para no interrumpir otros sonidos
        const sonido = audio.cloneNode();
        sonido.currentTime = 0;
        sonido.play().catch(() => {});
    } catch (error) {
        console.log('No se pudo reproducir el audio:', error);
    }
}

// Guardo los elementos donde se muestran los resultados
let mostrarMovimientos = document.getElementById("movimientos");
let mostrarAciertos = document.getElementById("aciertos");
let mostrarTiempo = document.getElementById("tiempo");
let botonReiniciar = document.getElementById("reiniciar");

// Pongo cada imagen dos veces para crear las parejas
let numeros = [
    "artes-marciales.png", "artes-marciales.png",
    "baloncesto.png", "baloncesto.png",
    "bandera-de-acabado.png", "bandera-de-acabado.png",
    "guante-de-boxeo.png", "guante-de-boxeo.png",
    "natacion.png", "natacion.png",
    "pelota-de-futbol.png", "pelota-de-futbol.png",
    "podio.png", "podio.png",
    "voleibol.png", "voleibol.png"
];

function mezclarNumeros() {
    numeros = [...numeros].sort(() => { return Math.random() - 0.5 });
}

// Mezclo las tarjetas antes de empezar
mezclarNumeros();
console.log(numeros);

// Inicio el contador y bloqueo el tablero cuando se acaba el tiempo
function contarTiempo() {
    if (tiempoRegresivoId !== null) {
        clearInterval(tiempoRegresivoId);
    }

    tiempoRegresivoId = setInterval(() => {
        timer--;
        mostrarTiempo.innerHTML = `Tiempo: ${timer} segundos`;

        if (timer <= 0) {
            clearInterval(tiempoRegresivoId);
            tiempoRegresivoId = null;
            bloquearTarjetas();
            reproducirSonido(perdedorAudio);
        }
    }, 1000);
}

function reiniciarJuego() {
    clearInterval(tiempoRegresivoId);
    tiempoRegresivoId = null;

    tarjetasDestapadas = 0;
    tarjeta1 = null;
    tarjeta2 = null;
    primerResultado = null;
    segundoResultado = null;
    movimientos = 0;
    aciertos = 0;
    temorizador = false;
    timer = timerInicial;

    mezclarNumeros();
    mostrarMovimientos.innerHTML = "Movimientos: 0";
    mostrarAciertos.innerHTML = "Aciertos: 0";
    mostrarTiempo.innerHTML = `Tiempo: ${timerInicial} segundos`;

    for (let i = 0; i <= 15; i++) {
        let tarjeta = document.getElementById(`btn${i}`);
        tarjeta.innerHTML = " ";
        tarjeta.disabled = false;
    }
}

// Reinicio la partida cuando se presiona el botón
botonReiniciar.addEventListener("click", reiniciarJuego);

// Muestro todas las tarjetas y las bloqueo al terminar el tiempo
function bloquearTarjetas() {
    for (let i = 0; i <= 15; i++) {
        let tarjetaBloqueada = document.getElementById(`btn${i}`);
        tarjetaBloqueada.innerHTML = `<img src="/memorama/images/${numeros[i]}" alt="">`;
        reproducirSonido(clickAudio);
        tarjetaBloqueada.disabled = true;
    }
}

// Volteo una tarjeta y reviso si forma pareja
function destapar(id) {
    sonidosHabilitados = true;
    reproducirSonido(clickAudio);

    if (temorizador == false) {
        contarTiempo();
        temorizador = true;
    }

    if (tarjetasDestapadas == 0) {
        tarjeta1 = document.getElementById(`btn${id}`);
        primerResultado = numeros[id];
        tarjeta1.innerHTML = `<img src="/memorama/images/${primerResultado}" alt="">`;
        tarjeta1.disabled = true;
        tarjetasDestapadas = 1;
    } else if (tarjetasDestapadas == 1) {
        if (tarjeta1 === document.getElementById(`btn${id}`)) {
            return;
        }

        tarjeta2 = document.getElementById(`btn${id}`);
        segundoResultado = numeros[id];
        tarjeta2.innerHTML = `<img src="/memorama/images/${segundoResultado}" alt="">`;
        tarjeta2.disabled = true;

        movimientos++;
        mostrarMovimientos.innerHTML = `Movimientos: ${movimientos}`;

        if (primerResultado == segundoResultado) {
            tarjetasDestapadas = 0;
            aciertos++;
            mostrarAciertos.innerHTML = `Aciertos: ${aciertos}`;
            reproducirSonido(correctoAudio);

            if (aciertos == 8) {
                clearInterval(tiempoRegresivoId);
                tiempoRegresivoId = null;
                mostrarAciertos.innerHTML = `Aciertos: ${aciertos} 😎`;
                mostrarTiempo.innerHTML = `Exelente, solo tardaste ${timerInicial - timer} segundos`;
                mostrarMovimientos.innerHTML = `Movimientos: ${movimientos} 😎`;
            }

        } else {
            reproducirSonido(errorAudio);
            setTimeout(() => {
                tarjeta1.innerHTML = " ";
                tarjeta2.innerHTML = " ";
                tarjeta1.disabled = false;
                tarjeta2.disabled = false;
                tarjeta1 = null;
                tarjeta2 = null;
                tarjetasDestapadas = 0;
            }, 2000);
        }
    }
}
