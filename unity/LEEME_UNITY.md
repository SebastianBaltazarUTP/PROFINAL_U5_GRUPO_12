# TermoRack en Unity (VR)

Scripts para el proyecto `VR_TA5` (Unity 2022.3.47f1, URP, Meta XR SDK 78 y Meta XR Simulator).

| Archivo | Qué hace |
| --- | --- |
| `Scripts/TermoRackApiClient.cs` | Consulta `GET /api/racks` cada 2 s y avisa a los paneles. Teclas F6, F7 y F8 para cambiar el escenario |
| `Scripts/RackPanel.cs` | Texto de temperatura, humedad y estado sobre cada rack. Luces LED del color del estado (parpadean en crítico) |
| `Scripts/PanelSalaNOC.cs` | Pantalla general de la sala: estado global, escenario y hora |
| `Editor/TermoRackSceneBuilder.cs` | Menú **TermoRack > Crear sala de servidores**: arma los 3 racks, las luces, los textos y la pantalla |

## Pasos

1. Copiar la carpeta `Assets/TermoRack` dentro de `VR_TA5/Assets/` (si Claude ya la dejó ahí, saltar este paso). Esperar a que Unity compile.
2. Abrir la escena que usaron en la TA5 (por ejemplo `Assets/Scenes/Terminal/TerminalScene.unity`).
3. En la vista **Scene**, navegar hasta el lugar donde debe ir la sala (por ejemplo, frente al punto donde aparece el jugador).
4. Menú superior **TermoRack > Crear sala de servidores**. Aparece el objeto `TermoRack_SalaServidores`. Moverlo o rotarlo si hace falta: el frente de los racks mira hacia -Z.
5. El menú también activa *Player Settings > Allow downloads over HTTP = Always allowed*, necesario porque la API local usa `http://`.
6. Guardar la escena (Ctrl + S).
7. Levantar la API: `docker compose up -d` (o `python demo_sin_docker.py`) en la carpeta del proyecto.
8. Darle **Play** con el Meta XR Simulator activo. Los paneles deben mostrar las temperaturas en 2 a 3 segundos.
9. Probar con las teclas: **F7** falla del aire acondicionado, **F8** sobrecarga del rack-02 y **F6** operación normal.

## Colores

Verde = normal · amarillo = en riesgo · naranja = alerta · rojo parpadeante = crítico · gris = sin datos o sin conexión.

## Con un Quest real

En el objeto `TermoRack_SalaServidores`, componente **TermoRack Api Client**, cambiar `Api Url` a la IP de la PC en la misma red WiFi (por ejemplo `http://192.168.1.20:8000`). Puede hacer falta permitir el puerto 8000 en el firewall de Windows.

## Si algo no compila

Los scripts usan solo `UnityEngine`, `UnityEngine.Networking`, el Input System (ya instalado en el proyecto) y `TextMesh`, que viene incluido en Unity. No requieren importar TextMeshPro. Si aparece un error, copiar el mensaje de la consola de Unity para corregirlo.
