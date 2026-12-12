
/*
 * AI Agent Marketplace
 * Modulo 1: Registro y verificacion de cuentas.
 *
 * Robot de aprobacion automatica en C++.
 * Consulta las solicitudes pendientes cada 60 segundos.
 * Solicita al backend la validacion y aprobacion.
 * El backend gestiona el correo y los creditos de referidos.
 */

#include <curl/curl.h>

#include <csignal>
#include <cstdlib>
#include <iostream>
#include <fstream>
#include <sstream>
#include <string>
#include <chrono>
#include <thread>
#include <algorithm>


// Control de finalizacion segura del robot.
static volatile std::sig_atomic_t detener = 0;


static void manejar_senal(int) {
    detener = 1;
}


// Registro seguro de eventos.
// Conserva el archivo de log del robot original.
static void registrar(const std::string& mensaje) {
    std::cout << mensaje << std::endl;

    std::ofstream archivo(
        "/tmp/robot.log",
        std::ios::app
    );

    if (archivo.is_open()) {
        archivo << mensaje << std::endl;
    }
}


// Acumula las respuestas HTTP del backend.
static size_t acumular(
    char* datos,
    size_t tam,
    size_t n,
    void* destino
) {
    static_cast<std::string*>(destino)->append(
        datos,
        tam * n
    );

    return tam * n;
}


// Realiza solicitudes GET y POST mediante libcurl.
static std::string solicitar(
    const std::string& url,
    const std::string& token,
    bool post,
    long* codigo
) {
    std::string cuerpo;
    *codigo = 0;

    CURL* curl = curl_easy_init();

    if (!curl) {
        return cuerpo;
    }

    std::string encabezado =
        "X-Internal-Token: " + token;

    curl_slist* encabezados = curl_slist_append(
        nullptr,
        encabezado.c_str()
    );

    if (!encabezados) {
        curl_easy_cleanup(curl);
        return cuerpo;
    }

    curl_easy_setopt(
        curl,
        CURLOPT_URL,
        url.c_str()
    );

    curl_easy_setopt(
        curl,
        CURLOPT_HTTPHEADER,
        encabezados
    );

    curl_easy_setopt(
        curl,
        CURLOPT_CONNECTTIMEOUT,
        5L
    );

    curl_easy_setopt(
        curl,
        CURLOPT_TIMEOUT,
        15L
    );

    curl_easy_setopt(
        curl,
        CURLOPT_WRITEFUNCTION,
        acumular
    );

    curl_easy_setopt(
        curl,
        CURLOPT_WRITEDATA,
        &cuerpo
    );

    curl_easy_setopt(
        curl,
        CURLOPT_NOSIGNAL,
        1L
    );

    if (post) {
        curl_easy_setopt(
            curl,
            CURLOPT_POST,
            1L
        );

        curl_easy_setopt(
            curl,
            CURLOPT_POSTFIELDS,
            ""
        );
    }

    CURLcode resultado = curl_easy_perform(curl);

    if (resultado == CURLE_OK) {
        curl_easy_getinfo(
            curl,
            CURLINFO_RESPONSE_CODE,
            codigo
        );
    } else {
        registrar(
            std::string("[robot] Error de comunicacion: ")
            + curl_easy_strerror(resultado)
        );
    }

    curl_slist_free_all(encabezados);
    curl_easy_cleanup(curl);

    return cuerpo;
}


// Valida que el identificador sea numerico.
static bool id_valido(const std::string& id) {
    return !id.empty()
        && id.size() <= 20
        && std::all_of(
            id.begin(),
            id.end(),
            [](char c) {
                return c >= '0' && c <= '9';
            }
        );
}


// Ejecuta un ciclo de aprobacion automatica.
static void ejecutar_ciclo(
    const std::string& backend,
    const std::string& token
) {
    long codigo = 0;

    std::string respuesta = solicitar(
        backend + "/api/internal/pendientes",
        token,
        false,
        &codigo
    );

    if (codigo != 200) {
        registrar(
            "[robot] Error consultando pendientes. HTTP "
            + std::to_string(codigo)
        );

        return;
    }

    std::istringstream lineas(respuesta);
    std::string linea;

    int total = 0;
    int aprobadas = 0;
    int omitidas = 0;
    int errores = 0;

    while (!detener && std::getline(lineas, linea)) {

        size_t separador = linea.find('|');

        if (separador == std::string::npos) {
            continue;
        }

        std::string id = linea.substr(
            0,
            separador
        );

        if (!id_valido(id)) {
            continue;
        }

        total++;

        registrar(
            "[robot] Procesando cuenta #" + id
        );

        long estado = 0;

        solicitar(
            backend
                + "/api/internal/cuentas/"
                + id
                + "/aprobar",
            token,
            true,
            &estado
        );

        if (estado == 200) {

            aprobadas++;

            registrar(
                "[robot] Cuenta #" + id
                + " aprobada automaticamente."
            );

        } else if (estado == 422) {

            omitidas++;

            registrar(
                "[robot] Cuenta #" + id
                + " con perfil incompleto."
            );

        } else if (estado == 409 || estado == 404) {

            omitidas++;

            registrar(
                "[robot] Cuenta #" + id
                + " ya procesada o inexistente."
            );

        } else {

            errores++;

            registrar(
                "[robot] Error en cuenta #" + id
                + ". HTTP "
                + std::to_string(estado)
            );
        }
    }

    registrar(
        "[robot] Ciclo terminado."
        " Pendientes: " + std::to_string(total)
        + " | Aprobadas: " + std::to_string(aprobadas)
        + " | Omitidas: " + std::to_string(omitidas)
        + " | Errores: " + std::to_string(errores)
    );
}

static void ejecutar_despacho(const std::string& backend, const std::string& token) {
    long codigo = 0;
    solicitar(backend + "/api/internal/despachar", token, true, &codigo);
    if (codigo == 200) registrar("[robot] Ciclo de despacho completado.");
    else registrar("[robot] Error en despacho. HTTP " + std::to_string(codigo));
}


// Punto de entrada del robot.
int main(int argc, char** argv) {

    std::signal(SIGTERM, manejar_senal);
    std::signal(SIGINT, manejar_senal);

    const char* backend =
        std::getenv("BACKEND_URL");

    const char* token =
        std::getenv("WORKER_TOKEN");

    const char* intervalo_txt =
        std::getenv("WORKER_INTERVAL_SECONDS");

    std::string url_backend =
        backend ? backend : "http://backend:8000";

    // El token es obligatorio.
    // No se utilizan credenciales predeterminadas.
    if (!token || !*token) {

        registrar(
            "[robot] WORKER_TOKEN no configurado."
        );

        return 1;
    }

    std::string token_worker = token;

    // Intervalo predeterminado de 60 segundos.
    int intervalo = 60;

    if (intervalo_txt) {
        try {
            intervalo = std::stoi(intervalo_txt);
        } catch (...) {
            intervalo = 60;
        }
    }

    if (intervalo < 1) {
        intervalo = 60;
    }

    if (curl_global_init(CURL_GLOBAL_DEFAULT)
        != CURLE_OK) {

        registrar(
            "[robot] No fue posible iniciar libcurl."
        );

        return 1;
    }

    const bool solo_despacho = argc > 1 && std::string(argv[1]) == "dispatch";
    registrar(
        "[robot] Iniciado. Intervalo: "
        + std::to_string(intervalo)
        + " segundos."
    );

    // Ciclo periodico de aprobacion.
    while (!detener) {

        auto inicio =
            std::chrono::steady_clock::now();

        if (solo_despacho) ejecutar_despacho(url_backend, token_worker);
        else ejecutar_ciclo(url_backend, token_worker);

        auto siguiente =
            inicio + std::chrono::seconds(intervalo);

        while (
            !detener
            && std::chrono::steady_clock::now()
                < siguiente
        ) {
            std::this_thread::sleep_for(
                std::chrono::milliseconds(200)
            );
        }
    }

    curl_global_cleanup();

    registrar("[robot] Detenido.");

    return 0;
}
