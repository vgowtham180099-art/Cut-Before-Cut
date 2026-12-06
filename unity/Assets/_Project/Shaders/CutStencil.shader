// Stencil pass for solid cut faces. Draws the clipped structure's surfaces into the stencil buffer only: back faces
// add one, front faces subtract one, so pixels where the view ray is inside the (clipped) solid end up non-zero.
// CBYC/CutCap then paints exactly those pixels. Needs a closed mesh.
Shader "CBYC/CutStencil"
{
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "Opaque" "Queue" = "Geometry+100" }
        Pass
        {
            Name "Stencil"
            Cull Off
            ZWrite Off
            ZTest Always
            ColorMask 0
            Stencil
            {
                Ref 0
                CompBack Always
                PassBack IncrWrap
                FailBack IncrWrap
                ZFailBack IncrWrap
                CompFront Always
                PassFront DecrWrap
                FailFront DecrWrap
                ZFailFront DecrWrap
            }

            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile_instancing
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

            float4 _CBYC_ClipPlane;
            float _CBYC_ClipEnabled;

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
                clip(-(dot(_CBYC_ClipPlane.xyz, IN.positionWS) + _CBYC_ClipPlane.w));
                return 0;
            }
            ENDHLSL
        }
    }
}
