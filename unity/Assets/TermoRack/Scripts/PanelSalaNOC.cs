// TermoRack - Grupo 12 - Proyecto Final HDP TIC
// Pantalla general de la sala (estilo centro de control): estado global, escenario y hora.
using UnityEngine;

namespace TermoRack
{
    public class PanelSalaNOC : MonoBehaviour
    {
        public TextMesh textoEstado;
        public TextMesh textoDetalle;
        public Renderer marco;

        MaterialPropertyBlock bloque;

        void Awake() { bloque = new MaterialPropertyBlock(); }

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
            var color = TermoRackApiClient.ColorEstado(sala.estado_general);
            if (textoEstado)
            {
                textoEstado.text = "SALA DE SERVIDORES: " + TermoRackApiClient.EtiquetaEstado(sala.estado_general);
                textoEstado.color = color;
            }
            if (textoDetalle)
            {
                string hora = string.IsNullOrEmpty(sala.actualizado) || sala.actualizado.Length < 19
                    ? "-" : sala.actualizado.Substring(11, 8);
                textoDetalle.text = "Escenario: " + sala.modo_simulacion + "   |   Actualizado " + hora +
                                    "\nF6 normal  |  F7 falla del aire  |  F8 sobrecarga rack-02";
            }
            Pintar(color);
        }

        void AlFallarConexion(string error)
        {
            if (textoEstado)
            {
                textoEstado.text = "SIN CONEXION CON LA API";
                textoEstado.color = TermoRackApiClient.ColorEstado("sin_datos");
            }
            if (textoDetalle) textoDetalle.text = error + "\nRevisa que Docker o demo_sin_docker.py estén corriendo";
            Pintar(TermoRackApiClient.ColorEstado("sin_datos"));
        }

        void Pintar(Color c)
        {
            if (!marco) return;
            marco.GetPropertyBlock(bloque);
            bloque.SetColor("_BaseColor", c);
            bloque.SetColor("_Color", c);
            bloque.SetColor("_EmissionColor", c * 1.5f);
            marco.SetPropertyBlock(bloque);
        }
    }
}
