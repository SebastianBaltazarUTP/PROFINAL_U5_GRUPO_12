// TermoRack - Grupo 12 - Proyecto Final HDP TIC
// Consulta la API de TermoRack cada pocos segundos y avisa a los paneles de la escena VR.
using System;
using System.Collections;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;
#if ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
#endif

namespace TermoRack
{
    [Serializable]
    public class RackDto
    {
        public string rack_id;
        public string nombre;
        public float temperatura;
        public float humedad;
        public string estado;      // normal, en_riesgo, alerta, critico, sin_datos
        public string tendencia;   // subiendo, estable, bajando
        public float pendiente_c_min;
    }

    [Serializable]
    public class SalaDto
    {
        public string sala;
        public string estado_general;
        public string modo_simulacion;
        public string actualizado;
        public RackDto[] racks;
    }

    public class TermoRackApiClient : MonoBehaviour
    {
        [Tooltip("URL de la API. En el editor o el Meta XR Simulator: http://localhost:8000. " +
                 "En un Quest real: la IP de la PC en la misma red WiFi, por ejemplo http://192.168.1.20:8000")]
        public string apiUrl = "http://localhost:8000";

        [Tooltip("Segundos entre consultas")]
        public float intervalo = 2f;

        [Header("Atajos de teclado para la demo (cambian el escenario simulado)")]
        public bool atajosTeclado = true;

        public static event Action<SalaDto> DatosActualizados;
        public static event Action<string> ErrorConexion;

        public SalaDto Ultimo { get; private set; }
        public bool Conectado { get; private set; }

        IEnumerator Start()
        {
            var espera = new WaitForSeconds(intervalo);
            while (true)
            {
                yield return Consultar();
                yield return espera;
            }
        }

        IEnumerator Consultar()
        {
            using (var req = UnityWebRequest.Get(apiUrl.TrimEnd('/') + "/api/racks"))
            {
                req.timeout = 4;
                yield return req.SendWebRequest();
                if (req.result != UnityWebRequest.Result.Success)
                {
                    Conectado = false;
                    ErrorConexion?.Invoke(req.error);
                    yield break;
                }
                try
                {
                    Ultimo = JsonUtility.FromJson<SalaDto>(req.downloadHandler.text);
                    Conectado = true;
                    DatosActualizados?.Invoke(Ultimo);
                }
                catch (Exception e)
                {
                    Debug.LogWarning("[TermoRack] Respuesta no válida de la API: " + e.Message);
                }
            }
        }

        /// <summary>Cambia el escenario simulado: normal, falla_aire o sobrecarga_rack02.</summary>
        public void CambiarModo(string modo)
        {
            StartCoroutine(EnviarModo(modo));
        }

        IEnumerator EnviarModo(string modo)
        {
            var cuerpo = Encoding.UTF8.GetBytes("{\"modo\": \"" + modo + "\"}");
            using (var req = new UnityWebRequest(apiUrl.TrimEnd('/') + "/api/simulacion", "POST"))
            {
                req.uploadHandler = new UploadHandlerRaw(cuerpo);
                req.downloadHandler = new DownloadHandlerBuffer();
                req.SetRequestHeader("Content-Type", "application/json");
                req.timeout = 4;
                yield return req.SendWebRequest();
                if (req.result == UnityWebRequest.Result.Success)
                    Debug.Log("[TermoRack] Escenario cambiado a " + modo);
                else
                    Debug.LogWarning("[TermoRack] No se pudo cambiar el escenario: " + req.error + " " + req.downloadHandler.text);
            }
        }

        void Update()
        {
            if (!atajosTeclado) return;
#if ENABLE_INPUT_SYSTEM
            var teclado = Keyboard.current;
            if (teclado == null) return;
            if (teclado.f6Key.wasPressedThisFrame) CambiarModo("normal");
            if (teclado.f7Key.wasPressedThisFrame) CambiarModo("falla_aire");
            if (teclado.f8Key.wasPressedThisFrame) CambiarModo("sobrecarga_rack02");
#elif ENABLE_LEGACY_INPUT_MANAGER
            if (Input.GetKeyDown(KeyCode.F6)) CambiarModo("normal");
            if (Input.GetKeyDown(KeyCode.F7)) CambiarModo("falla_aire");
            if (Input.GetKeyDown(KeyCode.F8)) CambiarModo("sobrecarga_rack02");
#endif
        }

        // ------------------------------------------------------------ utilidades para los paneles
        public static Color ColorEstado(string estado)
        {
            switch (estado)
            {
                case "normal": return new Color(0.13f, 0.77f, 0.37f);
                case "en_riesgo": return new Color(0.92f, 0.70f, 0.03f);
                case "alerta": return new Color(0.98f, 0.45f, 0.09f);
                case "critico": return new Color(0.94f, 0.27f, 0.27f);
                default: return new Color(0.42f, 0.45f, 0.50f);
            }
        }

        public static string EtiquetaEstado(string estado)
        {
            switch (estado)
            {
                case "normal": return "NORMAL";
                case "en_riesgo": return "EN RIESGO";
                case "alerta": return "ALERTA";
                case "critico": return "CRITICO";
                default: return "SIN DATOS";
            }
        }
    }
}
