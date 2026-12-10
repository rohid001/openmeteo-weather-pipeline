{#
    Gagal bila ada kombinasi kolom kunci yang muncul lebih dari sekali.
    Contoh di YAML:
        data_tests:
            - unique_combination:
                arguments:
                    columns: [location_id, fetched_hour]
#}
{% test unique_combination(model, columns) %}

select
    {{ columns | join(', ') }},
    count(*) as row_count
from {{ model }}
group by {{ columns | join(', ') }}
having count(*) > 1

{% endtest %}