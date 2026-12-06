using System;
using System.Collections.Generic;
using Newtonsoft.Json;

namespace CutBeforeYouCut.Data
{
    // Mirrors contracts/schemas/twin-manifest.schema.json (schema_version 0.1) in the companion workspace.

    [Serializable]
    public class TwinManifest
    {
        [JsonProperty("schema_version")] public string SchemaVersion;
        [JsonProperty("case_id")] public string CaseId;
        [JsonProperty("twin_version")] public int TwinVersion;
        [JsonProperty("parent_twin_version")] public int? ParentTwinVersion;
        [JsonProperty("created_at")] public DateTime CreatedAt;
        [JsonProperty("research_only")] public bool ResearchOnly = true;
        [JsonProperty("coordinate_frame")] public CoordinateFrame CoordinateFrame;
        [JsonProperty("source")] public SourceInfo Source;
        [JsonProperty("pipeline")] public PipelineInfo Pipeline;
        [JsonProperty("structures")] public List<StructureInfo> Structures = new();

        public static TwinManifest Parse(string json)
        {
            var m = JsonConvert.DeserializeObject<TwinManifest>(json);
            m.Validate();
            return m;
        }

        public void Validate()
        {
            if (SchemaVersion != "0.1") throw new FormatException($"Unsupported manifest schema_version '{SchemaVersion}'.");
            if (CoordinateFrame == null || CoordinateFrame.Authoritative != "DICOM_LPS" || CoordinateFrame.Units != "mm"
                || CoordinateFrame.MeshExport != "GLTF_RSP_METRES")
                throw new FormatException("Manifest coordinate_frame does not match ADR 0001; refusing to display.");
            if (Structures == null || Structures.Count == 0) throw new FormatException("Manifest has no structures.");
        }
    }

    [Serializable]
    public class CoordinateFrame
    {
        [JsonProperty("authoritative")] public string Authoritative;
        [JsonProperty("units")] public string Units;
        [JsonProperty("mesh_export")] public string MeshExport;
    }

    [Serializable]
    public class SourceInfo
    {
        [JsonProperty("modality")] public string Modality;
        [JsonProperty("dataset")] public string Dataset;
        [JsonProperty("voxel_spacing_mm")] public float[] VoxelSpacingMm;
        [JsonProperty("dimensions")] public int[] Dimensions;
        [JsonProperty("validation_warnings")] public List<string> ValidationWarnings = new();
    }

    [Serializable]
    public class PipelineInfo
    {
        [JsonProperty("version")] public string Version;
        [JsonProperty("segmentation_model")] public string SegmentationModel;
        [JsonProperty("mesh_method")] public string MeshMethod;
    }

    public enum StructureType { Organ, Tumor, Vessel, Segment, Other }

    public enum ReviewStatus { AiUnreviewed, InReview, Reviewed, Rejected }

    [Serializable]
    public class StructureInfo
    {
        [JsonProperty("id")] public string Id;
        [JsonProperty("type")] public string TypeRaw;
        [JsonProperty("label")] public string Label;
        [JsonProperty("mesh")] public string Mesh;
        [JsonProperty("sha256")] public string Sha256;
        [JsonProperty("mesh_lod1")] public string MeshLod1;
        [JsonProperty("sha256_lod1")] public string Sha256Lod1;
        [JsonProperty("triangle_count_lod1")] public int TriangleCountLod1;
        [JsonProperty("mask")] public string Mask;
        [JsonProperty("color_rgba")] public float[] ColorRgba;
        [JsonProperty("review_status")] public string ReviewStatusRaw;
        [JsonProperty("reviewer")] public string Reviewer;
        [JsonProperty("triangle_count")] public int TriangleCount;

        [JsonIgnore]
        public StructureType Type => TypeRaw switch
        {
            "organ" => StructureType.Organ,
            "tumor" => StructureType.Tumor,
            "vessel" => StructureType.Vessel,
            "segment" => StructureType.Segment,
            _ => StructureType.Other
        };

        [JsonIgnore]
        public ReviewStatus ReviewStatus => ReviewStatusRaw switch
        {
            "reviewed" => ReviewStatus.Reviewed,
            "in_review" => ReviewStatus.InReview,
            "rejected" => ReviewStatus.Rejected,
            _ => ReviewStatus.AiUnreviewed
        };
    }
}
