// TermoRack - Grupo 12 - Proyecto Final HDP TIC
// Menú del editor: TermoRack > Crear sala de servidores.
// Arma en la escena abierta 3 racks con luces LED, paneles de texto y una pantalla general,
// todo conectado a la API. Se ubica donde esté mirando la vista Scene.
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace TermoRack.EditorTools
{
    public static class TermoRackSceneBuilder
    {
        const string CarpetaMateriales = "Assets/TermoRack/Materiales";

        [MenuItem("TermoRack/Crear sala de servidores")]
        public static void CrearSala()
        {
            var raiz = new GameObject("TermoRack_SalaServidores");
            Undo.RegisterCreatedObjectUndo(raiz, "Crear sala TermoRack");
            raiz.transform.position = PuntoInicial();
            raiz.AddComponent<TermoRackApiClient>();

            var matRack = CrearMaterial("TR_Rack", new Color(0.12f, 0.13f, 0.15f), false);
            var matPuerta = CrearMaterial("TR_Puerta", new Color(0.05f, 0.06f, 0.07f), false);
            var matLed = CrearMaterial("TR_Led", new Color(0.42f, 0.45f, 0.50f), true);
            var matPantalla = CrearMaterial("TR_Pantalla", new Color(0.03f, 0.04f, 0.06f), false);

            string[] ids = { "rack-01", "rack-02", "rack-03" };
            string[] nombres = { "Servidores web", "Base de datos", "Almacenamiento" };
            for (int i = 0; i < ids.Length; i++)
                CrearRack(raiz.transform, ids[i], nombres[i], new Vector3((i - 1) * 1.4f, 0f, 0f), matRack, matPuerta, matLed);

            CrearPantallaGeneral(raiz.transform, matPantalla, matLed);
            ConfigurarHttp();

            Selection.activeGameObject = raiz;
            EditorSceneManager.MarkSceneDirty(raiz.scene);
            Debug.Log("[TermoRack] Sala creada. Muévela con la herramienta Move si hace falta, guarda la escena y dale Play.");
        }

        static Vector3 PuntoInicial()
        {
            var vista = SceneView.lastActiveSceneView;
            Vector3 punto = vista != null ? vista.pivot : Vector3.zero;
            // Apoyar la sala sobre el piso de la escena si hay un collider debajo
            if (Physics.Raycast(punto + Vector3.up * 5f, Vector3.down, out var hit, 50f))
                punto = hit.point;
            return punto;
        }

        static void CrearRack(Transform padre, string id, string nombre, Vector3 pos,
                              Material matRack, Material matPuerta, Material matLed)
        {
            var rack = new GameObject("Rack_" + id);
            rack.transform.SetParent(padre, false);
            rack.transform.localPosition = pos;

            Cubo("Gabinete", rack.transform, new Vector3(0f, 1f, 0f), new Vector3(0.6f, 2f, 1f), matRack);
            Cubo("Puerta", rack.transform, new Vector3(0f, 1f, -0.505f), new Vector3(0.54f, 1.9f, 0.01f), matPuerta);

            // Tiras LED verticales al frente + "servidores" con luz de estado
            var leds = new Renderer[8];
            leds[0] = Cubo("LED_Izq", rack.transform, new Vector3(-0.24f, 1f, -0.515f), new Vector3(0.02f, 1.8f, 0.01f), matLed);
            leds[1] = Cubo("LED_Der", rack.transform, new Vector3(0.24f, 1f, -0.515f), new Vector3(0.02f, 1.8f, 0.01f), matLed);
            for (int s = 0; s < 6; s++)
                leds[2 + s] = Cubo("LED_Servidor_" + (s + 1), rack.transform,
                                   new Vector3(0.15f, 0.35f + s * 0.27f, -0.515f), new Vector3(0.05f, 0.02f, 0.01f), matLed);

            var luzGo = new GameObject("Luz_Estado");
            luzGo.transform.SetParent(rack.transform, false);
            luzGo.transform.localPosition = new Vector3(0f, 1.2f, -0.9f);
            var luz = luzGo.AddComponent<Light>();
            luz.type = LightType.Point;
            luz.range = 2.5f;
            luz.intensity = 1.5f;

            var panel = rack.AddComponent<RackPanel>();
            panel.rackId = id;
            panel.indicadores = leds;
            panel.luzEstado = luz;
            panel.textoTitulo = Texto("Titulo", rack.transform, new Vector3(0f, 2.55f, -0.3f), id.ToUpper() + "\n" + nombre, 0.018f, Color.white);
            panel.textoValores = Texto("Valores", rack.transform, new Vector3(0f, 2.28f, -0.3f), "--.- °C", 0.022f, Color.white);
            panel.textoEstado = Texto("Estado", rack.transform, new Vector3(0f, 2.08f, -0.3f), "SIN DATOS", 0.02f, Color.gray);
        }

        static void CrearPantallaGeneral(Transform padre, Material matPantalla, Material matLed)
        {
            var pantalla = new GameObject("Pantalla_NOC");
            pantalla.transform.SetParent(padre, false);
            pantalla.transform.localPosition = new Vector3(0f, 3.3f, 0.6f);

            Cubo("Fondo", pantalla.transform, Vector3.zero, new Vector3(4.2f, 0.9f, 0.05f), matPantalla);
            var marco = Cubo("Marco", pantalla.transform, new Vector3(0f, -0.47f, -0.01f), new Vector3(4.2f, 0.04f, 0.04f), matLed);

            var noc = pantalla.AddComponent<PanelSalaNOC>();
            noc.marco = marco;
            noc.textoEstado = Texto("Estado_Sala", pantalla.transform, new Vector3(0f, 0.15f, -0.04f), "TermoRack - conectando...", 0.03f, Color.white);
            noc.textoDetalle = Texto("Detalle", pantalla.transform, new Vector3(0f, -0.18f, -0.04f), "", 0.016f, new Color(0.7f, 0.75f, 0.8f));
        }

        static Renderer Cubo(string nombre, Transform padre, Vector3 pos, Vector3 escala, Material mat)
        {
            var go = GameObject.CreatePrimitive(PrimitiveType.Cube);
            go.name = nombre;
            go.transform.SetParent(padre, false);
            go.transform.localPosition = pos;
            go.transform.localScale = escala;
            var r = go.GetComponent<Renderer>();
            r.sharedMaterial = mat;
            return r;
        }

        static TextMesh Texto(string nombre, Transform padre, Vector3 pos, string contenido, float tamano, Color color)
        {
            var go = new GameObject(nombre);
            go.transform.SetParent(padre, false);
            go.transform.localPosition = pos;
            var tm = go.AddComponent<TextMesh>();
            var fuente = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
            tm.font = fuente;
            tm.text = contenido;
            tm.fontSize = 64;
            tm.characterSize = tamano;
            tm.anchor = TextAnchor.MiddleCenter;
            tm.alignment = TextAlignment.Center;
            tm.color = color;
            go.GetComponent<MeshRenderer>().sharedMaterial = fuente.material;
            return tm;
        }

        static Material CrearMaterial(string nombre, Color color, bool emisivo)
        {
            if (!AssetDatabase.IsValidFolder(CarpetaMateriales))
            {
                Directory.CreateDirectory(CarpetaMateriales);
                AssetDatabase.Refresh();
            }
            string ruta = CarpetaMateriales + "/" + nombre + ".mat";
            var existente = AssetDatabase.LoadAssetAtPath<Material>(ruta);
            if (existente != null) return existente;

            var shader = Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard");
            var mat = new Material(shader) { name = nombre };
            mat.SetColor("_BaseColor", color);
            mat.SetColor("_Color", color);
            if (emisivo)
            {
                mat.EnableKeyword("_EMISSION");
                mat.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;
                mat.SetColor("_EmissionColor", color * 2f);
            }
            AssetDatabase.CreateAsset(mat, ruta);
            return mat;
        }

        static void ConfigurarHttp()
        {
            // La API local usa http://. Unity 2022 lo bloquea por defecto ("Allow downloads over HTTP").
            if (PlayerSettings.insecureHttpOption != InsecureHttpOption.AlwaysAllowed)
            {
                PlayerSettings.insecureHttpOption = InsecureHttpOption.AlwaysAllowed;
                Debug.Log("[TermoRack] Player Settings: 'Allow downloads over HTTP' = Always allowed.");
            }
        }

        [MenuItem("TermoRack/Permitir HTTP (API local)")]
        public static void PermitirHttp() => ConfigurarHttp();
    }
}
