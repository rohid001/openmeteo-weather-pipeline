{#
    Gagal bila ada nilai di luar rentang [min_value, max_value].
    Nilai null dilewati (pakai not_null terpisah bila kolom wajib terisi).
    Salah satu batas boleh dikosongkan, misalnya hanya min_value: 0.
    contoh di YAML:
        data_tests:
            - accepted_range:
                arguments:
                    min_value: 0
                    max_value: 100
#}
{% test accepted_range(model, column_name, min_value=none, max_value=none) %}

select {{ column_name }} as out_of_range_value
from {{ model }}
where {{ column_name }} is not null
    and (
        false
        {% if min_value is not none %} or {{ column_name }} < {{ min_value }} {% endif %}
        {% if max_value is not none %} or {{ column_name }} > {{ max_value }} {% endif %}
    )

{% endtest %}