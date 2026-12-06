using System;
using System.Collections.Generic;
using Newtonsoft.Json;

namespace CutBeforeYouCut.Data
{
    // Mirrors contracts/schemas/measurements.schema.json (0.1). Values are authoritative backend results (ADR 0002).
    [Serializable]
    public class MeasurementsDoc
    {
        [JsonProperty("schema_version")] public string SchemaVersion;
        [JsonProperty("case_id")] public string CaseId;
        [JsonProperty("twin_version")] public int TwinVersion;
        [JsonProperty("measurements")] public List<Measurement> Measurements = new();

        public static MeasurementsDoc Parse(string json) => JsonConvert.DeserializeObject<MeasurementsDoc>(json);
    }

    [Serializable]
    public class Measurement
    {
        [JsonProperty("id")] public string Id;
        [JsonProperty("kind")] public string Kind;
        [JsonProperty("structures")] public List<string> Structures = new();
        [JsonProperty("value")] public double Value;
        [JsonProperty("unit")] public string Unit;
        [JsonProperty("method")] public string Method;
        [JsonProperty("method_version")] public string MethodVersion;
        [JsonProperty("closest_points_lps_mm")] public List<float[]> ClosestPointsLpsMm;
        [JsonProperty("warnings")] public List<string> Warnings;
    }
}
