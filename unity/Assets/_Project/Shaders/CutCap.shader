// The cut face itself: a large quad on the cutting plane that only draws where CBYC/CutStencil left a non-zero
// stencil value, and resets the stencil as it goes (so each structure's pass starts clean). Coplanar caps of
// different structures use ZTest LEqual, so later (smaller) structures paint over the liver's cap.
Shader "CBYC/CutCap"
{
    Properties { _BaseColor ("Color", Color) = (0.85, 0.7, 0.66, 1) }
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "Opaque" "Queue" = "Geometry+101" }
        Pass
        {
            Name "Cap"
            Cull Off
            ZWrite On
            ZTest LEqual
            Stencil { Ref 0 Comp NotEqual Pass Zero Fail Zero ZFail Zero }

            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile_instancing
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            CBUFFER_START(UnityPerMaterial)
                half4 _BaseColor;
            CBUFFER_END
            float4 _CBYC_ClipPlane;

            struct Attributes { float4 positionOS : POSITION; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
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
                return o;
            }

            half4 frag (Varyings IN) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(IN);
                float3 n = normalize(_CBYC_ClipPlane.xyz);
                float3 V = normalize(GetWorldSpaceViewDir(IN.positionWS));
                if (dot(n, V) < 0) n = -n;                               // light the side the viewer sees
                Light light = GetMainLight();
                half wrap = saturate((dot(n, light.direction) + 0.5) / 1.5);
                half3 col = _BaseColor.rgb * (SampleSH(n) * 0.85 + light.color * wrap * 0.75);
                return half4(col, 1);
            }
            ENDHLSL
        }
    }
}
