#version 450

layout(location = 0) in vec3 vColor;
layout(location = 0) out vec4 fragColor;

layout(push_constant) uniform PushConstants {
    float phase;
} pc;

void main() {
    float pulso = 0.75 + 0.25 * sin(pc.phase);
    fragColor = vec4(vColor * pulso, 1.0);
}
