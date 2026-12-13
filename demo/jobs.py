"""Fictional listings curated to expose how the preference bonus changes the ranking."""
from service.skills import slug

# Company, title, city, monthly salary in million VND, skills, duties and evidence.
ROWS = [
    ("Mây Studio", "Marketing Assistant", "Hanoi", "10–14", "Canva,CapCut",
     "Create product visuals and short social videos for independent Vietnamese brands.",
     {"can_bang_cuoc_song": "Work from home on Fridays.", "phu_cap": "The team covers lunch on office days."}),
    ("Paper Kite", "Content Creator", "Ho Chi Minh City", "12–17", "Canva,CapCut,SEO",
     "Plan social campaigns, edit short videos and turn customer questions into search-friendly articles.",
     {"dao_tao": "We pay for an SEO course in your first month.", "thiet_bi": "You receive a laptop on your first day."}),
    ("Cedar Press", "Social Media Coordinator", "Da Nang", "11–15", "Canva,Google Analytics,Excel",
     "Schedule social posts and share weekly reports on audience growth.",
     {"thang_tien": "A six-month review sets out the path to channel lead."}),
    ("Haze Films", "Video Editor", "Hanoi", "15–22", "CapCut,Premiere,After Effects",
     "Cut interviews, add subtitles and prepare vertical edits for short-form channels.",
     {"thiet_bi": "We provide a video editing workstation.", "phu_cap": "We cover travel to shoots."}),
    ("Sông Analytics", "Data Analyst", "Hanoi", "18–26", "SQL,Python,Excel",
     "Investigate retention, build cohort reports and share weekly recommendations with the growth team.",
     {"can_bang_cuoc_song": "Choose two remote days each week.", "thiet_bi": "A laptop and external display are included."}),
    ("Orbit Goods", "Business Intelligence Analyst", "Ho Chi Minh City", "20–29", "SQL,Python,Excel,Power BI",
     "Build dashboards for category managers and reconcile forecasts with monthly sales.",
     {"dao_tao": "We fund one Power BI certification per year.", "thang_tien": "Analysts can progress to senior analyst after two review cycles."}),
    ("Alto Finance", "Reporting Specialist", "Da Nang", "14–20", "Excel,SQL,Tableau",
     "Build financial reports and investigate differences between billing and payments.",
     {"phu_cap": "A monthly transport allowance is included."}),
    ("Lantern Labs", "Data Engineer", "Ho Chi Minh City", "28–42", "Python,SQL,Spark,ETL,AWS",
     "Maintain batch pipelines and design tests for data quality in the warehouse.",
     {"thiet_bi": "Choose your development laptop.", "can_bang_cuoc_song": "This role is fully remote in Vietnam."}),
    ("Fieldwork", "Product Designer", "Hanoi", "22–32", "Figma,UI/UX,Illustrator",
     "Prototype mobile flows, interview customers and refine our design system.",
     {"dao_tao": "We sponsor an annual accessibility workshop.", "can_bang_cuoc_song": "Work remotely up to three days per week."}),
    ("Form Atelier", "Visual Designer", "Ho Chi Minh City", "16–24", "Figma,Illustrator,Photoshop",
     "Design campaign identities and prepare digital assets for retail launches.",
     {"thiet_bi": "We supply a calibrated monitor and a drawing tablet."}),
    ("Ink & Pine", "Graphic Designer", "Da Nang", "13–19", "Photoshop,Canva,Illustrator",
     "Develop packaging concepts and adapt existing designs for online campaigns.",
     {"thang_tien": "A published career ladder covers junior to lead designer."}),
    ("Koi Systems", "Frontend Developer", "Hanoi", "24–36", "React,TypeScript,JavaScript,CSS",
     "Build accessible booking flows and improve frontend performance on mobile devices.",
     {"can_bang_cuoc_song": "The team works remotely on Mondays and Fridays."}),
    ("Offset Studio", "Design Engineer", "Ho Chi Minh City", "25–38", "React,TypeScript,Figma,HTML,CSS",
     "Turn Figma prototypes into reusable React components and document them for designers.",
     {"dao_tao": "Each engineer receives an annual learning budget.", "thiet_bi": "Choose a laptop and testing devices."}),
    ("Northstar", "Backend Developer", "Hanoi", "24–35", "Python,FastAPI,PostgreSQL,Docker,Git",
     "Build APIs and background workers for a Vietnamese logistics platform.",
     {"thang_tien": "The team defines promotion milestones at onboarding.", "dao_tao": "New hires get weekly mentoring and technical training."}),
    ("Lotus Cloud", "Platform Engineer", "Da Nang", "30–45", "Linux,AWS,Kubernetes,Docker,Terraform",
     "Automate releases and improve observability for container workloads.",
     {"phu_cap": "On-call shifts include a separate allowance.", "dao_tao": "We reimburse cloud certification fees."}),
    ("Atlas Works", "Java Engineer", "Ho Chi Minh City", "25–40", "Java,Spring Boot,SQL,Git",
     "Develop payment services and maintain integration tests for partner banks.",
     {"can_bang_cuoc_song": "You can work remotely twice a week.", "phu_cap": "Lunch is subsidized every weekday."}),
    ("Woven AI", "Machine Learning Engineer", "Hanoi", "32–48", "Python,PyTorch,Machine Learning,Pandas",
     "Train recommendation models and evaluate quality across product categories.",
     {"dao_tao": "We cover one applied ML course each quarter.", "thiet_bi": "A GPU workstation is included."}),
    ("Nếp Living", "Interior Designer", "Hanoi", "17–26", "AutoCAD,SketchUp,Photoshop",
     "Prepare residential layouts and render materials for client presentations.",
     {"phu_cap": "Our studio covers travel to building sites."}),
]


def load_jobs(catalog):
    jobs, labels = [], {}
    for company, title, city, salary, names, duties, benefits in ROWS:
        skills = []
        for name in names.split(","):
            skill = catalog.lookup(name)
            key = skill.skill_id if skill else "joblens:" + slug(name)
            labels[key] = name
            skills.append(key)
        jobs.append(dict(id=slug(company), company=company, title=title, city=city, salary=salary,
                         skills=skills, duties=duties, benefits=benefits))
    return jobs, labels
