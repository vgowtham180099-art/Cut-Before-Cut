// Anatomy shader (URP): smooth wrapped diffuse + sky ambient + soft Blinn-Phong highlight + fresnel rim, opacity,
// a selection glow, and a global cutting plane. Closed meshes use Cull Back (the solid cap fills the cut); when caps
// are off the material switches to Cull Off and shades back faces darker. Single-pass instanced stereo safe.
Shader "CBYC/Anatomy"
{
    Properties
    {
        _BaseColor ("Base Color", Color) = (0.8, 0.8, 0.8, 1)
        _Opacity ("Opacity", Range(0, 1)) = 1
        _Smoothness ("Highlight sharpness", Range(8, 128)) = 48
        _SpecStrength ("Highlight strength", Range(0, 1)) = 0.28
        _RimStrength ("Rim strength", Range(0, 1)) = 0.35
        _Glow ("Selection glow", Color) = (0, 0, 0, 0)
        [HideInInspector] _Cull ("Cull", Float) = 2
        [HideInInspector] _SrcBlend ("Src", Float) = 1
        [HideInInspector] _DstBlend ("Dst", Float) = 0
        [HideInInspector] _ZWrite ("ZWrite", Float) = 1
    }
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "Opaque" "Queue" = "Geometry" }
        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Blend [_SrcBlend] [_DstBlend]
            ZWrite [_ZWrite]
            Cull [_Cull]

            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile_instancing
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            CBUFFER_START(UnityPerMaterial)
                half4 _BaseColor;
                half _Opacity;
                half _Smoothness;
                half _SpecStrength;
                half _RimStrength;
                half4 _Glow;
            CBUFFER_END

            float4 _CBYC_ClipPlane;   // xyz = world normal toward the removed side, w = -dot(n, point)
            float _CBYC_ClipEnabled;

            struct Attributes
            {
                float4 positionOS : POSITION;
                float3 normalOS : NORMAL;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
                float3 normalWS : TEXCOORD1;
                UNITY_VERTEX_INPUT_INSTANCE_ID
                UNITY_VERTEX_OUTPUT_STEREO
            };

            Varyings vert (Attributes IN)
            {
                Varyings o;
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_TRANSFER_INSTANCE_ID(IN, o);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(o);
                VertexPositionInputs p = GetVertexPositionInputs(IN.positionOS.xyz);
                o.positionCS = p.positionCS;
                o.positionWS = p.positionWS;
                o.normalWS = TransformObjectToWorldNormal(IN.normalOS);
                return o;
            }

            half4 frag (Varyings IN, bool front : SV_IsFrontFace) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(IN);
                if (_CBYC_ClipEnabled > 0.5)
                    clip(-(dot(_CBYC_ClipPlane.xyz, IN.positionWS) + _CBYC_ClipPlane.w));

                float3 N = normalize(IN.normalWS) * (front ? 1.0 : -1.0);
                float3 V = normalize(GetWorldSpaceViewDir(IN.positionWS));
                Light light = GetMainLight();
                float ndl = dot(N, light.direction);
                float wrap = saturate((ndl + 0.35) / 1.35);                    // soft terminator: organs are not hard-edged
                half3 ambient = SampleSH(N);
                half3 albedo = _BaseColor.rgb;
                half3 diffuse = albedo * (ambient * 0.9 + light.color * wrap);
                float3 H = normalize(light.direction + V);
                half spec = pow(saturate(dot(N, H)), _Smoothness) * _SpecStrength * saturate(ndl * 4);
                half rim = pow(1.0 - saturate(dot(N, V)), 3.0) * _RimStrength;
                half3 col = diffuse + light.color * spec + rim * lerp(albedo, half3(1, 1, 1), 0.5) * 0.6 + _Glow.rgb;
                if (!front) col *= 0.55;
                return half4(col, _Opacity);
            }
            ENDHLSL
        }
    }
}
