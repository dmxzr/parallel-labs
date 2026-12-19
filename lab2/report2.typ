#import "@preview/modern-g7-32:0.2.0": gost

#set document(title: "Лабораторная работа № 2. Выделение ресурса параллелизма", author: "Дмитрий Ясенов")

#show: gost.with(
  ministry: "Министерство науки и высшего образования РФ",
  organization: (
    full: "Национальный исследовательский ядерный университет «МИФИ»",
    short: "НИЯУ МИФИ",
  ),
  subject: "Лабораторная работа № 2. Выделение ресурса параллелизма. Технология OpenMP",
  city: "Москва",
  performers: ((title: "", name: "Дмитрий Ясенов", position: "Студент группы Б24-515"),),
  text-size: (default: 12pt, small: 10pt),
  add-pagebreaks: false,
)

#set par(leading: 0.58em, spacing: 1.05em)
#show heading: set block(above: 1.2em, below: 0.8em)

#let read-results(file) = csv(file).slice(1).map(row => (
  p: int(row.at(0)), time: float(row.at(1)), speedup: float(row.at(2)),
  efficiency: float(row.at(3)), model-speedup: float(row.at(4)),
  model-efficiency: float(row.at(5)), deviation: float(row.at(6)),
  alpha: float(row.at(7)), std: if row.len() > 8 { float(row.at(8)) },
))
#let mac = read-results("results_macos_m5.csv")
#let linux = read-results("results_linux.csv")
#let fitted-alpha = mac.first().alpha
#let baseline = mac.first().time
#let best = mac.sorted(key: row => row.time).first()
#let at-p(series, p) = series.find(row => row.p == p)
#let at-sixteen = at-p(mac, 16)
#let fit = mac.filter(row => row.p <= 4)
#let rmse = calc.sqrt(fit.map(row => calc.pow(row.speedup - row.model-speedup, 2)).sum() / fit.len())
#let decimal(value, digits: 3) = str(calc.round(value, digits: digits)).replace(".", ",")
#let ms(value) = decimal(value * 1000)
#let percent(value) = decimal(value * 100, digits: 1)

= Цель и рабочая среда

Цель работы — выделить независимые вычисления в последовательном поиске первого вхождения заданного числа, реализовать параллельный поиск на OpenMP и оценить его ускорение и эффективность.

Основные измерения проведены на MacBook Air (Mac17,3) с процессором Apple M5, 16 ГБ оперативной памяти LPDDR5 и macOS 26.6 (64-разрядная архитектура arm64). Процессор имеет четыре производительных и шесть энергоэффективных ядер. Для подготовки материалов использован Visual Studio Code. Программа собрана GCC 16.2.0 из Homebrew с флагами `-O2 -fopenmp`. Используется GNU `libgomp` с OpenMP 5.2 (`_OPENMP=202111`). Измерения выполнены без привязки потоков к ядрам (`OMP_PROC_BIND=FALSE`).

Для сравнения сохранены результаты предыдущего запуска на Intel Core i5-10300H (четыре ядра и восемь логических потоков), 3,7 ГиБ оперативной памяти, Kali GNU/Linux Rolling (x86-64) и GCC 13.3.0 с OpenMP 4.5.

= Исследование алгоритма

== Последовательный поиск

Элементы массива рассматриваются слева направо. Поиск останавливается на первом совпадении и возвращает его индекс. Если весь массив просмотрен, возвращается −1.

В лучшем случае цель находится в первом элементе. Выполняется одно сравнение, сложность составляет $Theta(1)$. В худшем случае цель находится в последнем элементе либо отсутствует. Выполняется $N$ сравнений, сложность составляет $Theta(N)$. Если первое вхождение равновероятно находится в любой из $N$ позиций, среднее число сравнений равно $(1 + 2 + dots + N) / N = (N + 1) / 2$, поэтому сложность среднего случая составляет $Theta(N)$. Условие равновероятности относится к расчётной модели среднего случая.

#pagebreak(weak: true)
== Блок-схемы и реализация OpenMP

#let flowchart(title, file) = align(center)[
  *#title*
  #v(3mm)
  #image(file, width: 100%, height: 120mm, fit: "contain")
]

#figure(
  grid(columns: (1fr, 1fr), gutter: 6mm,
    flowchart([Последовательный поиск], "flowchart_sequential.png"),
    flowchart([Параллельный поиск], "flowchart_parallel.png"),
  ),
  kind: image,
  caption: [Блок-схемы поиска первого вхождения],
) <algorithms>

Проверки элементов независимы. Директива `parallel for` распределяет итерации между потоками, которые читают общий массив. Редукция `min` даёт каждому потоку свой промежуточный минимум и объединяет их после цикла. Общий минимум даёт индекс первого вхождения. Значение `INT_MAX` после редукции соответствует отсутствию совпадений. Все $N$ элементов проверяются при любом положении цели. При равномерном распределении и древовидном объединении минимумов вычислительная оценка составляет $O(N / p + log p)$.

Функция `omp_set_num_threads` задаёт размер команды, `omp_set_dynamic(0)` отключает динамическую настройку, а `omp_get_wtime` измеряет прошедшее время. Редукция объединяет результаты без конкурентной записи в общий индекс.

#pagebreak(weak: true)
= Методика и результаты измерений

В эксперименте 27 октября 2026 года использован массив из $N = 10 thin 000 thin 000$ целых чисел. Генератор `rand()` запускался с начальным значением 920214. Целевое число 16 записывалось в позицию $N / 2$. На всех конфигурациях найден индекс 5 000 000. Для каждого $p$ от 1 до 16 выполнено по 500 замеров: 250 по возрастанию числа потоков и 250 в обратном порядке. Перед каждой серией из 250 замеров выполнялось три прогревочных прохода.

Таймер охватывает параллельную область поиска и редукцию. Генерация массива выполняется до замера. За базу $T_1$ принято среднее время той же реализации на одном потоке. И при одном, и при нескольких потоках просматривается весь массив. Последовательный алгоритм из блок-схемы останавливается на первом совпадении.

Экспериментальные ускорение и эффективность вычислены по среднему времени $T_p$. Для сравнения использована модель Амдала с эффективной параллельной долей $alpha$.

#align(center)[$
  S_p = T_1 / T_p, quad E_p = S_p / p, quad
  S_A(p) = 1 / ((1 - alpha) + alpha / p), quad E_A(p) = S_A(p) / p,
  quad T_A(p) = T_1 / S_A(p).
$]

Параметр модели подобран по экспериментальным ускорениям для $p = 1, 2, 3, 4$. Перебор от 0 до 1 с шагом 0,0001 дал $alpha = #decimal(fitted-alpha, digits: 4)$ при RMSE #decimal(rmse, digits: 4). Остальные конфигурации показывают, как модель ведёт себя за пределами диапазона подбора.

== Масштабирование на Apple M5

Среднее время на одном потоке равно #ms(baseline) мс. Минимальное среднее получено при $p = #best.p$ и составляет #ms(best.time) мс. Ускорение в этой точке равно #decimal(best.speedup), эффективность — #percent(best.efficiency) %. Выборочное стандартное отклонение времени при $p = #best.p$ составляет #ms(best.std) мс. Оно показывает разброс отдельных запусков в точке с минимальным средним.

При 16 потоках среднее время составляет #ms(at-sixteen.time) мс, ускорение — #decimal(at-sixteen.speedup), эффективность — #percent(at-sixteen.efficiency) %. Модель Амдала даёт ускорение #decimal(at-sixteen.model-speedup). Конкуренция за ядра при $p > 10$, неоднородность ядер, пропускная способность памяти и накладные расходы OpenMP могут влиять на масштабирование. В эксперименте измерялось суммарное время поиска.

#pagebreak(weak: true)
== Эксперимент и модель Амдала на графиках

#figure(image("graph1_time_vs_p_macos_m5.png", width: 94%), caption: [Измеренное и расчётное время поиска])
#figure(image("graph2_speedup_macos_m5.png", width: 94%), caption: [Экспериментальное и расчётное ускорение])
#figure(image("graph3_efficiency_macos_m5.png", width: 94%), caption: [Экспериментальная и расчётная эффективность])

#pagebreak(weak: true)
== Сравнение аппаратно-программных платформ

#figure(image("graph4_time_system_comparison_macos_m5.png", width: 90%), caption: [Среднее время поиска на двух платформах])
#figure(image("graph5_speedup_system_comparison_macos_m5.png", width: 90%), caption: [Ускорение относительно одного потока на каждой платформе])

На восьми потоках ускорение на Apple M5 составило #decimal(at-p(mac, 8).speedup), на Intel Core i5-10300H — #decimal(at-p(linux, 8).speedup). Разница отражает совокупность условий, включая процессоры, компиляторы и настройки OpenMP. Для Linux сохранилась сводка средних по конфигурациям.

= Заключение

Реализован параллельный поиск первого вхождения с редукцией минимума. На Apple M5 наибольшее ускорение по средним временам составило #decimal(best.speedup) при $p = #best.p$. При дальнейшем увеличении числа потоков эффективность снизилась, а расхождение с моделью Амдала выросло. Сырые измерения и рассчитанные показатели сохранены в `measurements_macos_m5.csv` и `results_macos_m5.csv`.

#pagebreak(weak: true)
#heading(numbering: none)[Приложение А. Таблицы измерений]

#{
  set text(size: 10pt)
  show table.cell: set align(center)
  set table(stroke: 0.4pt, inset: (x: 4pt, y: 2.5pt))
  figure(table(
    columns: (0.65fr, 1fr, 1fr, 1fr, 1fr, 1fr, 1fr, 1fr),
    table.header([$p$], [$T_p$, мс], [$s_T$, мс], [$T_A$, мс], [$S_p$], [$E_p$], [$S_A$], [$E_A$]),
    ..mac.map(row => (
      str(row.p), ms(row.time), ms(row.std), ms(baseline / row.model-speedup), decimal(row.speedup),
      decimal(row.efficiency), decimal(row.model-speedup), decimal(row.model-efficiency),
    )).flatten(),
  ), caption: [Apple M5. Результаты 500 повторов в каждой конфигурации])

  figure(table(
    columns: (0.65fr, 1fr, 1fr, 1fr),
    table.header([$p$], [$T_p$, мс], [$S_p$], [$E_p$]),
    ..linux.map(row => (
      str(row.p), ms(row.time), decimal(row.speedup), decimal(row.efficiency),
    )).flatten(),
  ), caption: [Intel Core i5-10300H. Сохранённая сводка результатов])
}

$T_p$ — среднее время, $s_T$ — выборочное стандартное отклонение, $T_A$ — расчётное время по модели Амдала. Эффективность приведена в долях единицы.
