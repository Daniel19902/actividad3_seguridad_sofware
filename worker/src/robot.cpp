// Robot periódico endurecido en C++17 (servicios "worker-aprobacion" y "worker-despacho").
//
// Modos soportados vía WORKER_MODE:
//   - "aprobacion" (cada 60 s): consulta /api/internal/pendientes y aprueba automáticamente
//     las cuentas cuyo perfil cumpla criterios de completitud.
//   - "despacho"   (cada 1 s):  consulta /api/internal/programaciones/listas y despacha
//     las ejecuciones programadas cuya condición (recurrente o condicional) se cumpla.
//
// Medidas de seguridad aplicadas:
//   - Sin strcpy/sprintf/system() (elimina Buffer Overflow y OS Command Injection).
//   - Validación estricta de IDs numéricos antes de construir rutas HTTP.
//   - Límite de tamaño de respuesta en libcurl y timeouts explícitos.
//   - Sanitización de caracteres de control antes de registrar logs.

#include <curl/curl.h>

#include <algorithm>
#include <cctype>
#include <csignal>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <unistd.h>
#include <vector>

namespace {

constexpr size_t MAX_RESPUESTA_BYTES = 1024 * 1024;  // 1 MiB
volatile sig_atomic_t detener = 0;

void manejar_senal(int) { detener = 1; }

struct BufferRespuesta {
    std::string contenido;
    bool truncado = false;
};

size_t acumular_seguro(char* datos, size_t tam, size_t n, void* destino) {
    const size_t total = tam * n;
    auto* buf = static_cast<BufferRespuesta*>(destino);
    if (buf->contenido.size() + total > MAX_RESPUESTA_BYTES) {
        buf->truncado = true;
        return 0;  // Aborta transferencia si excede el máximo permitido
    }
    buf->contenido.append(datos, total);
    return total;
}

std::string sanitizar_log(const std::string& texto) {
    std::string limpio;
    limpio.reserve(texto.size());
    for (unsigned char c : texto) {
        if (c >= 32 && c != 127) {
            limpio.push_back(static_cast<char>(c));
        } else {
            limpio.push_back(' ');
        }
    }
    if (limpio.size() > 200) {
        limpio.resize(200);
        limpio += "...";
    }
    return limpio;
}

bool es_id_numerico(const std::string& valor) {
    return !valor.empty() && valor.size() <= 20 &&
           std::all_of(valor.begin(), valor.end(), [](unsigned char c) { return std::isdigit(c) != 0; });
}

void registrar_log(const std::string& linea) {
    const std::string segura = sanitizar_log(linea);
    std::cout << segura << std::endl;
    std::ofstream archivo("/tmp/robot.log", std::ios::app);
    if (archivo.is_open()) {
        archivo << segura << '\n';
    }
}

std::vector<std::string> dividir(const std::string& linea, char delimitador) {
    std::vector<std::string> partes;
    std::istringstream flujo(linea);
    std::string segmento;
    while (std::getline(flujo, segmento, delimitador)) {
        partes.push_back(segmento);
    }
    return partes;
}

std::string peticion_http(const std::string& metodo,
                          const std::string& url,
                          const std::string& token,
                          long* codigo,
                          long timeout_seg = 20L) {
    BufferRespuesta buf;
    *codigo = 0;

    CURL* curl = curl_easy_init();
    if (!curl) return buf.contenido;

    curl_slist* encabezados = nullptr;
    std::string header_token = "X-Internal-Token: " + token;
    encabezados = curl_slist_append(encabezados, header_token.c_str());

    if (metodo == "POST") {
        encabezados = curl_slist_append(encabezados, "Content-Type: application/json");
        curl_easy_setopt(curl, CURLOPT_POST, 1L);
        curl_easy_setopt(curl, CURLOPT_POSTFIELDS, "{}");
        curl_easy_setopt(curl, CURLOPT_POSTFIELDSIZE, 2L);
    }

    curl_easy_setopt(curl, CURLOPT_URL, url.c_str());
    curl_easy_setopt(curl, CURLOPT_HTTPHEADER, encabezados);
    curl_easy_setopt(curl, CURLOPT_CONNECTTIMEOUT, 5L);
    curl_easy_setopt(curl, CURLOPT_TIMEOUT, timeout_seg);
    curl_easy_setopt(curl, CURLOPT_FOLLOWLOCATION, 0L);
    curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, acumular_seguro);
    curl_easy_setopt(curl, CURLOPT_WRITEDATA, &buf);

    if (curl_easy_perform(curl) == CURLE_OK && !buf.truncado) {
        curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, codigo);
    }

    curl_slist_free_all(encabezados);
    curl_easy_cleanup(curl);
    return buf.contenido;
}

void ejecutar_ciclo_aprobacion(const std::string& backend, const std::string& token) {
    long codigo = 0;
    const std::string respuesta = peticion_http("GET", backend + "/api/internal/pendientes", token, &codigo);
    if (codigo != 200) {
        registrar_log("[robot-aprobacion] Error al consultar pendientes: HTTP " + std::to_string(codigo));
        return;
    }

    std::istringstream lineas(respuesta);
    std::string linea;
    int pendientes = 0;
    int aprobadas = 0;
    int incompletas = 0;

    while (std::getline(lineas, linea)) {
        if (!linea.empty() && linea.back() == '\r') linea.pop_back();
        if (linea.empty()) continue;

        auto campos = dividir(linea, '|');
        if (campos.size() < 4) continue;

        const std::string& id = campos[0];
        const std::string& nombre = campos[1];
        const std::string& email = campos[2];
        const std::string& completo = campos[3];

        if (!es_id_numerico(id)) continue;
        pendientes++;

        if (completo == "1") {
            long cod_aprob = 0;
            peticion_http("POST", backend + "/api/internal/cuentas/" + id + "/aprobar", token, &cod_aprob);
            if (cod_aprob == 200) {
                aprobadas++;
                registrar_log("[robot-aprobacion] Aprobada cuenta #" + id + ": " + nombre + " <" + email + ">");
            } else {
                registrar_log("[robot-aprobacion] No se pudo aprobar cuenta #" + id + " (HTTP " + std::to_string(cod_aprob) + ")");
            }
        } else {
            incompletas++;
            registrar_log("[robot-aprobacion] Omitida por perfil incompleto #" + id + ": " + nombre + " <" + email + ">");
        }
    }

    registrar_log("[robot-aprobacion] Ciclo terminado. Pendientes: " + std::to_string(pendientes) +
                  ", aprobadas: " + std::to_string(aprobadas) +
                  ", incompletas: " + std::to_string(incompletas));
}

void ejecutar_ciclo_despacho(const std::string& backend, const std::string& token, int& contador_silencioso) {
    long codigo = 0;
    const std::string respuesta = peticion_http("GET", backend + "/api/internal/programaciones/listas", token, &codigo);
    if (codigo != 200) {
        registrar_log("[robot-despacho] Error al consultar programaciones: HTTP " + std::to_string(codigo));
        return;
    }

    std::istringstream lineas(respuesta);
    std::string linea;
    int despachadas = 0;

    while (std::getline(lineas, linea)) {
        if (!linea.empty() && linea.back() == '\r') linea.pop_back();
        if (linea.empty()) continue;

        auto campos = dividir(linea, '|');
        if (campos.size() < 4) continue;

        const std::string& id = campos[0];
        const std::string& tipo = campos[1];
        const std::string& cuenta_id = campos[2];
        const std::string& agente_id = campos[3];

        if (!es_id_numerico(id)) continue;

        long cod_desp = 0;
        const std::string resp_desp =
            peticion_http("POST", backend + "/api/internal/programaciones/" + id + "/despachar", token, &cod_desp, 25L);
        despachadas++;
        registrar_log("[robot-despacho] Programacion #" + id + " (" + tipo + ", cuenta=" + cuenta_id +
                      ", agente=" + agente_id + ") -> HTTP " + std::to_string(cod_desp) + " " + resp_desp);
    }

    if (despachadas > 0) {
        contador_silencioso = 0;
    } else {
        contador_silencioso++;
        if (contador_silencioso >= 60) {
            std::cout << "[robot-despacho] Activo (sin programaciones listas en los ultimos 60 ciclos)." << std::endl;
            contador_silencioso = 0;
        }
    }
}

}  // namespace

int main() {
    std::signal(SIGTERM, manejar_senal);
    std::signal(SIGINT, manejar_senal);

    const char* backend_env = std::getenv("BACKEND_URL");
    const char* token_env = std::getenv("WORKER_TOKEN");
    const char* modo_env = std::getenv("WORKER_MODE");
    const char* intervalo_env = std::getenv("WORKER_INTERVAL_SECONDS");

    const std::string url_backend = backend_env ? backend_env : "http://backend:8000";
    const std::string token_worker = token_env ? token_env : "";
    const std::string modo = modo_env ? modo_env : "aprobacion";

    int intervalo = intervalo_env ? std::atoi(intervalo_env) : (modo == "despacho" ? 1 : 60);
    if (intervalo < 1) intervalo = 1;

    if (token_worker.empty()) {
        std::cerr << "[robot-" << modo << "] ERROR: WORKER_TOKEN no definido." << std::endl;
        return 1;
    }

    curl_global_init(CURL_GLOBAL_DEFAULT);
    registrar_log("[robot-" + modo + "] Iniciado. Intervalo: " + std::to_string(intervalo) + " s");

    int contador_silencioso = 0;
    while (!detener) {
        if (modo == "despacho") {
            ejecutar_ciclo_despacho(url_backend, token_worker, contador_silencioso);
        } else {
            ejecutar_ciclo_aprobacion(url_backend, token_worker);
        }

        for (int i = 0; i < intervalo * 5 && !detener; i++) {
            usleep(200000);
        }
    }

    curl_global_cleanup();
    registrar_log("[robot-" + modo + "] Detenido.");
    return 0;
}
