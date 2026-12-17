// Layered mountain silhouettes for the public pages. No remote assets.
function grove(start: number, count: number, height: number, base: number, slope: number, color: string) {
  return Array.from({length:count}, (_, i) => {
    const size = Math.round(height * (0.24 + ((i*31 + i*i*13) % 97) / 125));
    return <use key={i} href="#fir" x={start + i*8} y={Math.round(base - size - slope*i)}
      width={Math.round(size * .54)} height={size} fill={color} />;
  });
}

export default function Landscape() {
  return (
    <svg className="scenery" viewBox="0 0 1600 710" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0.7" y2="1">
          <stop stopColor="#fff"/><stop offset=".58" stopColor="#e4ecff"/><stop offset=".9" stopColor="#fff0e4"/>
        </linearGradient>
        <linearGradient id="fade">
          <stop stopColor="#fff"/><stop offset=".33" stopColor="white" stopOpacity=".91"/>
          <stop offset=".67" stopColor="white" stopOpacity="0"/>
        </linearGradient>
        <linearGradient id="haze" x2="0" y2="1">
          <stop stopColor="#b6c7fa"/><stop offset="1" stopColor="#f6e5ec"/>
        </linearGradient>
        <linearGradient id="water" x2="0" y2="1">
          <stop stopColor="#f1f3ff"/><stop offset="1" stopColor="#94affc"/>
        </linearGradient>
        <linearGradient id="near" x2="0" y2="1">
          <stop stopColor="#5373db"/><stop offset="1" stopColor="#243eaa"/>
        </linearGradient>
        <radialGradient id="light"><stop stopColor="#ffe0b7"/><stop offset="1" stopColor="#ffe5dc" stopOpacity="0"/></radialGradient>
        <symbol id="fir" viewBox="0 0 54 100">
          <path d="M25 0l8 21-4-1 10 15-6-1 11 17-8-2 12 18-9-3 14 21-22-6v21h-7V80L0 86l16-22-10 4 13-21-9 4 12-18-7 2 9-16-5 2Z"/>
        </symbol>
        <path id="bird" d="M0 0Q8 0 14 7Q18 0 28 -2Q19 2 15 11Z"/>
      </defs>
      <rect width="1600" height="710" fill="url(#sky)"/>
      <circle cx="1450" cy="296" r="405" fill="url(#light)"/>
      <circle cx="1450" cy="281" r="80" fill="#fff9e9"/>
      <g fill="#fff" opacity=".62">
        <path d="M770 207q86 3 106-9t90 2l128 7ZM1300 230q88-3 126-9t54-1q53-13 123-9v19Z"/>
        <path d="M1391 299q88-4 132-12t80 3v9Z"/>
      </g>
      <g fill="#41548c">
        <use href="#bird" transform="translate(1430 143) rotate(-12) scale(.94)"/>
        <use href="#bird" transform="translate(1471 125) rotate(8) scale(.58)"/>
        <use href="#bird" transform="translate(1473 168) rotate(6) scale(.7)"/>
        <use href="#bird" transform="translate(818 208) rotate(-10) scale(.73)"/>
        <use href="#bird" transform="translate(857 185) scale(.52)"/>
      </g>
      <path fill="url(#haze)" d="M0 443L251 391L432 507L527 459L582 451L711 375L760 401L829 360L958 431L1205 328L1322 369L1384 340L1395 344L1466 309L1492 318L1600 238V710H0Z"/>
      <path fill="#99b0f1" d="M0 438L188 493L312 437L550 550L727 473L769 430L802 421L846 384L914 427L1078 480L1235 430L1354 452L1440 403L1492 387L1548 335L1600 321V710H0Z"/>
      <path fill="#819dea" d="M0 486Q145 497 236 556T412 586L553 510L723 570L908 450L969 472L1111 514L1244 464L1345 494L1476 443L1600 361V710H0Z"/>
      <path fill="#597cdb" d="M0 503q117 29 193 83l213 48 238-46 113-56 73-17 109-60 233 112 201-53 109-37 118-69v302H0Z"/>
      <path fill="url(#water)" d="M0 583H1600V710H0Z"/>
      {Array.from({length: 92}, (_,i) => (
        <path key={i} d={`M${(i * 223)%1553} ${585+(i*i*7)%125}h${23+(i*47)%116}`} stroke="#fff" strokeWidth={i%3+1} opacity=".48"/>
      ))}
      <path fill="#6787e9" d="M0 564l206 24 131 21 214-32 63-34 120 5 154 42 69 10-310 2-319 66L0 659Z"/>
      {grove(723,23,52,552,-1.55,"#6787e9")}
      <path fill="url(#near)" d="M1600 471q-67 27-115 66t-133 48l-123 30-60 10 268 7 163 44Z"/>
      {grove(1370,32,88,592,3.2,"#5070d4")}
      <path fill="#203e98" d="M1600 528q-89 62-157 83t-149 45l-114 26 202 8 173 20h45Z"/>
      {grove(1400,28,118,638,3.25,"#203e98")}
      <path fill="#142971" d="M1600 608L1413 680L1325 710H1600Z"/>
      {grove(1450,26,161,689,3.2,"#142971")}
      <rect width="1600" height="710" fill="url(#fade)"/>
    </svg>
  );
}
