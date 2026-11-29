using System;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using CutBeforeYouCut.Data;
using GLTFast;
using UnityEngine;
using UnityEngine.Networking;

namespace CutBeforeYouCut.Twin
{
    /// <summary>
    /// Loads one immutable twin package (manifest + GLBs + measurements) from the backend or a local folder.
    /// Hierarchy: TwinRoot (this; grab/scale/placement) -> PatientSpace (centring offset only) -> structures.
    /// PatientSpace is the frame to use with PatientCoordinates.TwinLocalToLpsMm.
    /// </summary>
    public class TwinLoader : MonoBehaviour
    {
        public enum SourceKind { Server, LocalFolder }

        [Header("Source")]
        public SourceKind Source = SourceKind.Server;
        [Tooltip("Backend base URL (backend/app/main.py).")]
        public string ServerUrl = "http://127.0.0.1:8000";
        [Tooltip("Folder containing twin_<case>_v<N> packages, e.g. D:/Cut_Before_You_Cut_XR/sample_cases")]
        public string LocalCasesFolder = "";
        public string CaseId = "ircadb_01";
        public int TwinVersion = 1;
        public bool LoadOnStart = true;

        [Header("Display")]
        [Tooltip("Visual enlargement only. Never used for any number shown to users.")]
        public float DisplayScale = 1f;
        [Tooltip("Layer for the anatomy's mesh colliders (tools raycast against it).")]
        public string SurfaceLayerName = "TwinSurface";

        public TwinManifest Manifest { get; private set; }
        public MeasurementsDoc Measurements { get; private set; }
        public Transform PatientSpace { get; private set; }
        public readonly List<StructureNode> Structures = new();
        public readonly List<string> LoadErrors = new();
        public bool IsLoading { get; private set; }

        public event Action<TwinLoader> Loaded;

        async void Start()
        {
            if (LoadOnStart) await LoadAsync();
        }

        /// <summary>Where one load reads from. Fixed for the whole load so a mid-load change can never mix twins.</summary>
        readonly struct PackageRef
        {
            public readonly SourceKind Source;
            public readonly string Server, Folder, CaseId;
            public readonly int Version;

            public PackageRef(TwinLoader l)
            {
                Source = l.Source; Server = l.ServerUrl; Folder = l.LocalCasesFolder; CaseId = l.CaseId; Version = l.TwinVersion;
            }

            public string Uri(string relative)
            {
                if (Source == SourceKind.Server)
                    return $"{Server.TrimEnd('/')}/cases/{UnityWebRequest.EscapeURL(CaseId)}/twins/{Version}/files/{relative}";
                var root = Folder.Replace('\\', '/').TrimEnd('/');
                return $"file:///{root}/twin_{CaseId}_v{Version}/{relative}";
            }
        }

        PackageRef _pkg;
        bool _reloadRequested;

        string PackageUri(string relative) => _pkg.Uri(relative);

        /// <summary>Loads the twin named by CaseId/TwinVersion. If a load is running, this one runs right after it.</summary>
        public async Task LoadAsync()
        {
            if (IsLoading) { _reloadRequested = true; return; }
            IsLoading = true;
            _pkg = new PackageRef(this);
            LoadErrors.Clear();
            Structures.Clear();
            if (PatientSpace != null) Destroy(PatientSpace.gameObject);
            PatientSpace = new GameObject("PatientSpace").transform;
            PatientSpace.SetParent(transform, false);
            transform.localScale = Vector3.one * DisplayScale;

            try
            {
                Manifest = TwinManifest.Parse(Encoding.UTF8.GetString(await Download(PackageUri("manifest.json"))));
                if (Manifest.CaseId != _pkg.CaseId || Manifest.TwinVersion != _pkg.Version)
                    throw new InvalidOperationException($"manifest is for {Manifest.CaseId} v{Manifest.TwinVersion}, expected {_pkg.CaseId} v{_pkg.Version}");
                try
                {
                    Measurements = MeasurementsDoc.Parse(Encoding.UTF8.GetString(await Download(PackageUri("measurements.json"))));
                }
                catch (Exception e)
                {
                    Measurements = null;
                    LoadErrors.Add("Measurements unavailable: " + e.Message);
                }

                foreach (var s in Manifest.Structures)
                {
                    try { await LoadStructure(s); }
                    catch (Exception e) { LoadErrors.Add($"{s.Label}: {e.Message}"); Debug.LogError($"[TwinLoader] {s.Id}: {e}"); }
                }
                CentreOnTwin();
                Debug.Log($"[TwinLoader] Loaded {Manifest.CaseId} v{Manifest.TwinVersion}: {Structures.Count}/{Manifest.Structures.Count} structures, {LoadErrors.Count} error(s).");
            }
            catch (Exception e)
            {
                LoadErrors.Add("Twin could not be loaded: " + e.Message);
                Debug.LogError($"[TwinLoader] {e}");
            }
            finally
            {
                IsLoading = false;
                Loaded?.Invoke(this);
            }

            if (_reloadRequested)
            {
                _reloadRequested = false;
                await LoadAsync();
            }
        }

        async Task LoadStructure(StructureInfo s)
        {
            var uri = PackageUri(s.Mesh);
            var bytes = await Download(uri);
            if (!string.IsNullOrEmpty(s.Sha256) && !string.Equals(Sha256Hex(bytes), s.Sha256, StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("checksum mismatch; file differs from the reviewed twin, not displayed");

            var go = new GameObject(s.Id);
            go.transform.SetParent(PatientSpace, false);
            var gltf = new GltfImport();
            if (!await gltf.LoadGltfBinary(bytes, new Uri(uri)))
            {
                Destroy(go);
                throw new InvalidOperationException("glTF import failed");
            }
            await gltf.InstantiateMainSceneAsync(go.transform);

            // Exact surface colliders so tools (ruler, later cutting) can hit the anatomy itself.
            int layer = LayerMask.NameToLayer(SurfaceLayerName);
            foreach (var mf in go.GetComponentsInChildren<MeshFilter>())
            {
                var mc = mf.gameObject.AddComponent<MeshCollider>();
                mc.sharedMesh = mf.sharedMesh;
                if (layer >= 0) mf.gameObject.layer = layer;
            }

            var node = go.AddComponent<StructureNode>();
            node.Id = s.Id;
            node.Label = s.Label;
            node.Type = s.Type;
            node.ReviewStatus = s.ReviewStatus;
            if (s.ColorRgba is { Length: 4 }) node.BaseColor = new Color(s.ColorRgba[0], s.ColorRgba[1], s.ColorRgba[2], s.ColorRgba[3]);
            Structures.Add(node);
        }

        void CentreOnTwin()
        {
            if (Structures.Count == 0) return;
            var organ = Structures.Find(n => n.Type == StructureType.Organ) ?? Structures[0];
            var b = organ.LocalBounds(PatientSpace);
            foreach (var n in Structures) b.Encapsulate(n.LocalBounds(PatientSpace));
            PatientSpace.localPosition = -b.center;
            TwinBounds = new Bounds(Vector3.zero, b.size);

            // collider for grabbing the whole twin
            if (!TryGetComponent<BoxCollider>(out var box)) box = gameObject.AddComponent<BoxCollider>();
            box.center = Vector3.zero;
            box.size = b.size;
        }

        /// <summary>Bounds of the twin in TwinRoot local space (centred at origin).</summary>
        public Bounds TwinBounds { get; private set; }

        static async Task<byte[]> Download(string uri)
        {
            using var req = UnityWebRequest.Get(uri);
            req.timeout = 60;
            var op = req.SendWebRequest();
            while (!op.isDone) await Task.Yield();
            if (req.result != UnityWebRequest.Result.Success)
                throw new InvalidOperationException($"{req.error} ({uri})");
            return req.downloadHandler.data;
        }

        static string Sha256Hex(byte[] data)
        {
            using var sha = SHA256.Create();
            var hash = sha.ComputeHash(data);
            var sb = new StringBuilder(hash.Length * 2);
            foreach (var b in hash) sb.Append(b.ToString("x2"));
            return sb.ToString();
        }
    }
}
