using System;
using System.Collections.Generic;
using Newtonsoft.Json;

namespace CutBeforeYouCut.Data
{
    // Mirrors contracts/schemas/resection-plan.schema.json and the backend's /evaluate and /plans endpoints.

    [Serializable]
    public class PlanePayload
    {
        [JsonProperty("point_lps_mm")] public float[] PointLpsMm;
        [JsonProperty("normal_lps")] public float[] NormalLps;
    }

    [Serializable]
    public class EvaluateRequest
    {
        [JsonProperty("planes")] public List<PlanePayload> Planes = new();
        [JsonProperty("target_structure")] public string TargetStructure = "liver";
    }

    [Serializable]
    public class SavePlanRequest : EvaluateRequest
    {
        [JsonProperty("plan_id", NullValueHandling = NullValueHandling.Ignore)] public string PlanId;
        [JsonProperty("name")] public string Name;
        [JsonProperty("author", NullValueHandling = NullValueHandling.Ignore)] public string Author;
        [JsonProperty("notes", NullValueHandling = NullValueHandling.Ignore)] public string Notes;
    }

    [Serializable]
    public class TumourResult
    {
        [JsonProperty("structure")] public string Structure;
        [JsonProperty("status")] public string Status;
        [JsonProperty("fraction_resected")] public double FractionResected;
        [JsonProperty("margin_to_cut_mm")] public double? MarginToCutMm;
    }

    [Serializable]
    public class VesselResult
    {
        [JsonProperty("structure")] public string Structure;
        [JsonProperty("cut_surface_voxels")] public int CutSurfaceVoxels;
    }

    [Serializable]
    public class SegmentResult
    {
        [JsonProperty("structure")] public string Structure;
        [JsonProperty("volume_ml")] public double VolumeMl;
        [JsonProperty("resected_ml")] public double ResectedMl;
        [JsonProperty("fraction_resected")] public double FractionResected;
    }

    [Serializable]
    public class ResectionResult
    {
        [JsonProperty("resected_volume_ml")] public double ResectedVolumeMl;
        [JsonProperty("remnant_volume_ml")] public double RemnantVolumeMl;
        [JsonProperty("total_volume_ml")] public double TotalVolumeMl;
        [JsonProperty("remnant_fraction")] public double RemnantFraction;
        [JsonProperty("target_structure")] public string TargetStructure;
        [JsonProperty("tumours")] public List<TumourResult> Tumours = new();
        [JsonProperty("transected_vessels")] public List<VesselResult> TransectedVessels = new();
        [JsonProperty("segments")] public List<SegmentResult> Segments = new();
        [JsonProperty("method")] public string Method;
        [JsonProperty("method_version")] public string MethodVersion;
        [JsonProperty("computed_at")] public string ComputedAt;
        [JsonProperty("warnings")] public List<string> Warnings = new();
    }

    [Serializable]
    public class EvaluateResponse
    {
        [JsonProperty("results")] public ResectionResult Results;
        [JsonProperty("compute_ms")] public double ComputeMs;
    }

    [Serializable]
    public class PlanDoc
    {
        [JsonProperty("plan_id")] public string PlanId;
        [JsonProperty("name")] public string Name;
        [JsonProperty("revision")] public int Revision;
        [JsonProperty("case_id")] public string CaseId;
        [JsonProperty("twin_version")] public int TwinVersion;
        [JsonProperty("planes")] public List<PlanePayload> Planes = new();
        [JsonProperty("results")] public ResectionResult Results;
        [JsonProperty("compute_ms")] public double ComputeMs;
    }

    [Serializable]
    public class PlanSummary
    {
        [JsonProperty("plan_id")] public string PlanId;
        [JsonProperty("name")] public string Name;
        [JsonProperty("revision")] public int Revision;
        [JsonProperty("resected_volume_ml")] public double? ResectedVolumeMl;
        [JsonProperty("remnant_fraction")] public double? RemnantFraction;
    }
}

namespace CutBeforeYouCut.Data
{
    [Serializable]
    public class CompareCell
    {
        [JsonProperty("status")] public string Status;
        [JsonProperty("margin_to_cut_mm")] public double? MarginToCutMm;
        [JsonProperty("fraction_resected")] public double FractionResected;
    }

    [Serializable]
    public class CompareRow
    {
        [JsonProperty("plan_id")] public string PlanId;
        [JsonProperty("name")] public string Name;
        [JsonProperty("revision")] public int Revision;
        [JsonProperty("planes")] public int Planes;
        [JsonProperty("resected_volume_ml")] public double? ResectedVolumeMl;
        [JsonProperty("remnant_volume_ml")] public double? RemnantVolumeMl;
        [JsonProperty("remnant_fraction")] public double? RemnantFraction;
        [JsonProperty("tumours")] public Dictionary<string, CompareCell> Tumours = new();
        [JsonProperty("transected_vessels")] public List<string> TransectedVessels = new();
        [JsonProperty("warnings")] public List<string> Warnings = new();
    }

    [Serializable]
    public class CompareResponse
    {
        [JsonProperty("tumour_ids")] public List<string> TumourIds = new();
        [JsonProperty("labels")] public Dictionary<string, string> Labels = new();
        [JsonProperty("rows")] public List<CompareRow> Rows = new();
    }

    [Serializable]
    public class TwinVersionInfo
    {
        [JsonProperty("twin_version")] public int TwinVersion;
        [JsonProperty("parent_twin_version")] public int? ParentTwinVersion;
        [JsonProperty("created_at")] public string CreatedAt;
        [JsonProperty("has_masks")] public bool HasMasks;
        [JsonProperty("plans")] public int Plans;
    }
}
