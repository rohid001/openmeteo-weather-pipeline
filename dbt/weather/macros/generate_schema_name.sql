{#
    Pakai nama schema apa adanya (staging, marts), bukan gabungan bawaan dbt
    seperti "marts_staging". Model tanpa +schema masuk ke schema target (marts).
#}

{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro -%}