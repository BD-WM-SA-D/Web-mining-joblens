import {instance} from '@viz-js/viz'
import * as icons from 'lucide'
import sharp from 'sharp'
import fs from 'node:fs'
const viz=await instance(),out='./'
fs.mkdirSync(out,{recursive:true})
const diagrams=[
['01-overview','Kiến trúc tổng thể của JobLens','Tin tuyển dụng đi vào cả nhánh nghiên cứu và dịch vụ. Đánh giá công ty được xử lý riêng.','README.md, tinix/, absa/, service/',`
a Database Tinix|606.878 tin gốc
b Filter Làm sạch|451.940 tin
c Brain Phân tích tin|Ngành, kỹ năng, đãi ngộ
d ChartColumn Xu hướng|Theo ngành và năm
e Archive Dựng chỉ mục|Tin năm 2026
f Server Dịch vụ FastAPI|Trích kỹ năng và gợi ý
g MessagesSquare Đánh giá công ty|Văn bản nhận xét
h ScanText Tách câu|Theo bài đánh giá
i MessageSquareText Phân tích ý kiến|Khía cạnh và cảm xúc
j ChartPie Kết quả đánh giá|Theo khía cạnh
k UserRound Người dùng|Văn bản hoặc hồ sơ
`,'a>b>c>d b>e>f g>h>i>j k>f','agk','dfj','{rank=same;a;g;} {rank=same;b;h;k;} {rank=same;c;i;e;}'],
['02-mining','Từ tin tuyển dụng đến thống kê theo ngành','Từ điển chạy trên toàn bộ tin. PhoBERT chạy trên mẫu phân tầng gồm 48.226 tin.','tinix/clean.py, tinix/industry/, tinix/skills.py, tinix/benefits.py',`
a FileStack Tinix đã làm sạch|451.940 tin
c Brain Phân ngành|Sửa nhãn, TF-IDF và SVM
e BookOpen Từ điển kỹ năng|Toàn bộ tin
g Cpu PhoBERT|Mẫu phân tầng 48.226 tin
h ChartLine So sánh kỹ năng|Tỷ lệ tin có đề cập
i ScanText Mục quyền lợi|Tách theo câu
j ListChecks Luật từ khóa|11 nhóm đãi ngộ
k ChartColumn Thống kê đãi ngộ|Theo ngành và năm
`,'a>c>g>h a>e>h a>i>j>k c>k','a','hk',''],
['03-service','Hai điểm vào của dịch vụ FastAPI','Mũi tên nét đứt thể hiện bước tùy chọn. Người dùng có thể gửi trực tiếp hồ sơ kỹ năng.','service/app.py, service/index.py, service/skills.py',`
a FileText Văn bản đầu vào|POST /v1/skills:extract
b ScanText Trích kỹ năng|Từ điển hoặc PhoBERT
c Tags Kết quả trích xuất|Danh sách kỹ năng
d UserRound Hồ sơ kỹ năng|POST /v1/recommend
e ListFilter Xếp hạng|Kỹ năng và đãi ngộ
f ListChecks Kết quả gợi ý|Tin và lý do phù hợp
g Database Tinix năm 2026|Kỹ năng và quyền lợi
h FolderSync Dựng chỉ mục|service/index.py
i Archive Chỉ mục lưu sẵn|job_skills.json
`,'a>b>c d>e>f g>h>i i>e','adg','cf','{rank=same;a;g;} {rank=same;b;h;} {rank=same;c;i;d;} c->d[style=dashed,constraint=false];'],
['04-ranking','Cách dịch vụ chọn và xếp hạng tin','Chỉ tin trùng ít nhất một kỹ năng mới được xét. Ưu tiên đãi ngộ có thể thay đổi thứ hạng.','service/app.py, service/preference.py',`
a UserRound Hồ sơ|Mã kỹ năng
b Archive Chỉ mục|Kỹ năng từng tin
c GitCompare Đối chiếu|Có kỹ năng trùng?
d CircleMinus Không trùng|Loại khỏi danh sách
e Calculator Có trùng|Tính điểm kỹ năng
f Split Có ưu tiên đãi ngộ?|Kiểm tra yêu cầu
g SlidersHorizontal Có ưu tiên|Cộng điểm đãi ngộ
h ListOrdered Không ưu tiên|Giữ điểm kỹ năng
i Trophy Chọn k tin đầu|Sắp theo điểm
j ClipboardCheck Giải thích|Kỹ năng và bằng chứng
`,'a>c b>c c>d c>e e>f','ab','j','{rank=same;a;b;j;} {rank=same;c;i;} {rank=same;d;e;g;h;} g->f[dir=back]; h->f[dir=back]; i->g[dir=back]; i->h[dir=back]; j->i[dir=back];'],
['05-evaluation','Đánh giá ngoại tuyến và mô phỏng người dùng','Điểm xếp hạng đến từ tập kiểm tra. Mô phỏng dùng các giả định hành vi để kiểm tra thêm.','tinix/reco.py, sim/market.py, sim/run.py, sim/interact.py, sim/sensitivity.py',`
a FileText Tin năm 2025|Ít nhất hai kỹ năng
b UserRound Truy vấn kiểm tra|1.566 hồ sơ
c Database Tin năm 2026|42.478 ứng viên
d ListOrdered Xếp hạng ngoại tuyến|BM25 và TF-IDF
e ChartColumn Chấm theo tên nghề|nDCG@10, P@10, MRR
f UsersRound Hồ sơ mô phỏng|Sinh và kiểm tra
g MousePointerClick Tương tác giả lập|Xem, nhấp và ứng tuyển
h Handshake Kết quả giả lập|Phỏng vấn và nhận việc
i SlidersHorizontal Kiểm tra độ nhạy|Thay từng giả định
`,'a>b>d>e c>d c>g f>g>h>i','acf','ei','{rank=same;a;f;} {rank=same;b;g;}'],
['06-absa','Phân tích ý kiến trong đánh giá công ty','Một câu có thể khen lương và chê thời gian làm việc. Hai nhiệm vụ được chấm riêng.','absa/lexicon.py, absa/supervised.py, absa/score.py, absa/company_eval.py',`
a MessagesSquare Nhận xét công ty|Chia tập theo bài
b ScanText Câu đánh giá|348 câu kiểm tra
c BookOpen Từ điển khía cạnh|Nhận diện chủ đề
d Brain Hồi quy logistic|Phân loại cảm xúc
e Target F1 khía cạnh|0,753
f ChartColumn Macro-F1 cảm xúc|0,590
g MessageCircleWarning Nhận diện lời chê|Recall 53,3%
`,'a>b b>c>e b>d>f d>g','a','efg','']]
fs.writeFileSync('meta.json',JSON.stringify(diagrams))
for(let [name,title,note,refs,nodes,paths,src,end,extra] of diagrams){
let rows=nodes.trim().split('\n').map(r=>r.match(/^(\w+) (\w+) (.*?)\|(.*)$/).slice(1))
let dot='digraph G {graph [rankdir=LR, nodesep=.30,ranksep=.45,splines='+ (name.startsWith('04')?'polyline':'ortho') +',pad=.10,bgcolor="transparent",outputorder=edgesfirst];node [shape=box,width=2.62,height=1.08,fixedsize=true,style=filled,penwidth=1.2,fontname="Arial"];edge [color="#507582",penwidth=1.55,arrowsize=.70];'+extra
for(let [id,icon,t,u] of rows){
let [fill,line,fg]=src.includes(id)?['#E5EFFB','#83AACE','#123E69']:end.includes(id)?['#075953','#075953','#FFFFFF']:['#E3F5EE','#7CC2AD','#093F3A']
dot+=id+' [fillcolor="'+fill+'",color="'+line+'",fontcolor="'+fg+'",label=<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="1"><TR><TD HEIGHT="27"></TD></TR><TR><TD><FONT POINT-SIZE="14"><B>'+t+'</B></FONT></TD></TR><TR><TD><FONT POINT-SIZE="12">'+u+'</FONT></TD></TR></TABLE>>];'
}
dot+=paths.split(' ').map(p=>p.replaceAll('>','->')).join(';')+';}'
let svg=viz.renderString(dot,{format:'svg'}).replace(/<g id="node\d+" class="node">[\s\S]*?<\/g>/g,block=>{
let id=block.match(/<title>(\w+)</)[1],icon=rows.find(r=>r[0]===id)[1],pts=block.match(/points="([^"]+)/)[1].split(' ').map(p=>p.split(',').map(Number)),x=pts.map(p=>p[0]),y=pts.map(p=>p[1])
let ico=icons[icon].map(([tag,attrs])=>'<'+tag+' '+Object.entries(attrs).map(([k,v])=>k+'="'+v+'"').join(' ')+'/>').join('')
return block.replace('</g>','<g transform="translate('+((Math.min(...x)+Math.max(...x))/2-11)+' '+(Math.min(...y)+7)+') scale(.92)" stroke="'+(src.includes(id)?'#275E99':end.includes(id)?'#A4F6D5':'#007760')+'" stroke-linecap="round" stroke-linejoin="round" fill="none" stroke-width="1.8">'+ico+'</g></g>')
})
fs.writeFileSync(out+name+'.svg',svg)
fs.writeFileSync(out+name+'.dot',dot.replaceAll(';',';\n'))
let png=await sharp(Buffer.from(svg),{density:255}).png().toBuffer();fs.writeFileSync(out+name+'.png',png)
}
