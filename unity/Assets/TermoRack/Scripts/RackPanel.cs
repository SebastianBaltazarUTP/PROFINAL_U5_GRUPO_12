// TermoRack - Grupo 12 - Proyecto Final HDP TIC
// Muestra en VR la temperatura de un rack y cambia el color de sus luces según el estado.
using UnityEngine;

namespace TermoRack
{
    public class RackPanel : MonoBehaviour
    {
        [Tooltip("Debe coincidir con la API: rack-01, rack-02 o rack-03")]
        public string rackId = "rack-01";

        public TextMesh textoTitulo;
        public TextMesh textoValores;
        public TextMesh textoEstado;

        [Tooltip("Luces LED del rack que cambian de color")]
        public Renderer[] indicadores;
        public Light luzEstado;

        [Tooltip("Las luces parpadean cuando el rack está en estado crítico")]
        public bool parpadearEnCritico = true;

        MaterialPropertyBlock bloque;
        string estadoActual = "sin_datos";
        Color colorActual;

        void Awake()
        {
            bloque = new MaterialPropertyBlock();
            colorActual = TermoRackApiClient.ColorEstado(estadoActual);
            AplicarColor(colorActual);
        }

        void OnEnable()
        {
            TermoRackApiClient.DatosActualizados += AlRecibirDatos;
            TermoRackApiClient.ErrorConexion += AlFallarConexion;
        }

        void OnDisable()
        {
            TermoRackApiClient.DatosActualizados -= AlRecibirDatos;
            TermoRackApiClient.ErrorConexion -= AlFallarConexion;
        }

        void AlRecibirDatos(SalaDto sala)
        {
            if (sala == null || sala.racks == null) return;
            foreach (var rack in sala.racks)
            {
                if (rack.rack_id != rackId) continue;
                estadoActual = rack.estado;
                colorActual = TermoRackApiClient.ColorEstado(rack.estado);

                string flecha = rack.tendencia == "subiendo" ? "sube" : rack.tendencia == "bajando" ? "baja" : "estable";
                if (textoTitulo) textoTitulo.text = rack.rack_id.ToUpper() + "\n" + rack.nombre;
                // Texto corto para que no se cruce con el panel del rack vecino
                if (textoValores) textoValores.text =
                    rack.temperatura.ToString("0.0") + " °C\n" +
                    rack.humedad.ToString("0") + " %HR  " + flecha;
                if (textoEstado)
                {
                    textoEstado.text = TermoRackApiClient.EtiquetaEstado(rack.estado);
                    textoEstado.color = colorActual;
                }
                AplicarColor(colorActual);
                return;
            }
        }

        void AlFallarConexion(string error)
        {
            estadoActual = "sin_datos";
            colorActual = TermoRackApiClient.ColorEstado(estadoActual);
            if (textoEstado)
            {
                textoEstado.text = "SIN CONEXION";
                textoEstado.color = colorActual;
            }
            AplicarColor(colorActual);
        }

        void Update()
        {
            if (!parpadearEnCritico || estadoActual != "critico") return;
            float k = Mathf.PingPong(Time.time * 2f, 1f);   // parpadeo ~1 Hz
            AplicarColor(Color.Lerp(colorActual * 0.25f, colorActual, k));
        }

        void AplicarColor(Color c)
        {
            if (indicadores != null)
            {
                foreach (var r in indicadores)
                {
                    if (!r) continue;
                    r.GetPropertyBlock(bloque);
                    bloque.SetColor("_BaseColor", c);      // URP
                    bloque.SetColor("_Color", c);          // Built-in
                    bloque.SetColor("_EmissionColor", c * 2f);
                    r.SetPropertyBlock(bloque);
                }
            }
            if (luzEstado) luzEstado.color = c;
        }
    }
}
