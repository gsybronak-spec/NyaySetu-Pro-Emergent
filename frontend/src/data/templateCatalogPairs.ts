const CERTIFIED_COPY_CARD_HEADING_GU = "પ્રમાણિત નકલ મેળવવા બાબત (ત્રાહિત એડવોકેટ) માટે";

/**
 * Returns the Gujarati heading displayed exclusively on user-facing template cards,
 * keeping canonical template.name_gu unchanged across modals, form headers, and PDFs.
 */
export function getTemplateCardHeadingGu(
  pair: Pick<TemplateLogicalPair, "baseKey" | "guId" | "name_gu">
): string {
  if (
    pair.baseKey === "certified_copy_application" ||
    pair.guId === "certified_copy_application"
  ) {
    return CERTIFIED_COPY_CARD_HEADING_GU;
  }
  return pair.name_gu;
}

export interface TemplateLogicalPair {
  baseKey: string;
  guId: string;
  enId: string;
  name_gu: string;
  name_en: string;
  category: "Civil" | "Criminal" | "General" | "Bail";
  categories?: string[];
  description_gu: string;
  description_en: string;
  keywords_gu: string[];
  keywords_en: string[];
  transliterations: string[];
  aliases: string[];
}

export const TEMPLATE_LOGICAL_PAIRS: TemplateLogicalPair[] = [
  {
    baseKey: "document_exhibit_application",
    guId: "document_exhibit_application",
    enId: "document_exhibit_application",
    name_gu: "દસ્તાવેજને આંક પાડવા બાબતની અરજી",
    name_en: "Application for Marking Documents as Exhibits",
    category: "Civil",
    description_gu: "સદર દસ્તાવેજને રેકર્ડ પર લઈ તેને યોગ્ય આંક આપવાનો હુકમ કરવા બાબતની અરજી",
    description_en: "Application to take documents on record and assign exhibit numbers",
    keywords_gu: ["આંક", "દસ્તાવેજ", "આંક પાડવા", "પુરાવો", "પ્રદર્શન"],
    keywords_en: ["exhibit", "marking documents as exhibits", "document exhibit", "assign exhibit", "exhibit marking"],
    transliterations: ["aank", "aanke padva", "dastavejne aank padva", "exhibit arji"],
    aliases: [
      "document exhibit",
      "marking documents as exhibits",
      "exhibit marking",
      "aanke padva",
      "dastavejne aank padva",
      "દસ્તાવેજને આંક પાડવા બાબતની અરજી",
      "આંક પાડવાની અરજી",
      "આંક",
      "aanke",
      "exhibit",
      "aanke_padvani_arji",
    ],
  },
  {
    baseKey: "aanke_padvani_arji",
    guId: "aanke_padvani_arji_gu",
    enId: "aanke_padvani_arji_en",
    name_gu: "આંક પાડવાની અરજી",
    name_en: "Application to Exhibit Document",
    category: "General",
    description_gu: "દસ્તાવેજને પુરાવા તરીકે રેકોર્ડ પર લઈ આંક પાડવાની અરજી",
    description_en: "Application to mark/assign exhibit numbers to documents produced on record",
    keywords_gu: ["આંક", "આંક પાડવા", "નિશાની", "દસ્તાવેજ આંક", "પુરાવો આંક"],
    keywords_en: ["exhibit", "mark exhibit", "assign exhibit", "exhibit document", "tentative exhibit", "exhibit number"],
    transliterations: ["aanke", "aank", "anka", "nishani", "exhibit arji"],
    aliases: ["aanke", "exhibit", "દસ્તાવેજને આંકે પાડવાની અરજી", "આંક", "આંક પાડવાની અરજી"],
  },
  {
    baseKey: "certified_copy_application",
    guId: "certified_copy_application",
    enId: "certified_copy_application",
    name_gu: "પ્રમાણિત નકલ મેળવવા બાબત",
    name_en: "Application for Obtaining Certified Copy",
    category: "General",
    description_gu: "કોર્ટ કેસના દસ્તાવેજોની સહી-સિક્કાવાળી પ્રમાણિત નકલ મેળવવા બાબતની અરજી",
    description_en: "Application for obtaining certified copy of court documents",
    keywords_gu: ["પ્રમાણિત નકલ", "નકલ", "પ્રમાણિત", "સર્ટિફાઇડ કોપી", "પ્રમાણિત નકલ મેળવવા બાબત"],
    keywords_en: ["certified copy", "application for obtaining certified copy", "certified copy application", "court certified copy"],
    transliterations: ["pramanit nakal", "certified copy", "nakal", "pramanit nakal melavva babat"],
    aliases: [
      "certified copy",
      "pramanit nakal melavva babat",
      "પ્રમાણિત નકલ મેળવવા બાબત",
      "Application for Obtaining Certified Copy",
      "certified_copy_application",
    ],
  },
  {
    baseKey: "certified_report",
    guId: "certified_report_gu",
    enId: "certified_report_en",
    name_gu: "સર્ટિફાઇડ રિપોર્ટ / નકલ મેળવવાની અરજી",
    name_en: "Application for Certified Copy / Inspection Report",
    category: "General",
    description_gu: "કોર્ટ હુકમ કે દસ્તાવેજોની પ્રમાણિત સર્ટિફાઇડ નકલ મેળવવાની અરજી",
    description_en: "Application for certified copies of judicial orders, evidence, or inspection reports",
    keywords_gu: ["પ્રમાણિત નકલ", "નકલ", "સર્ટિફાઇડ રિપોર્ટ", "ઇન્સ્પેક્શન", "રેકોર્ડ તપાસણી"],
    keywords_en: ["certified copy", "inspection report", "case inspection", "court copy", "certified report", "nakal"],
    transliterations: ["pramanit nakal", "nakal", "certified report", "inspection"],
    aliases: ["certified copy", "પ્રમાણિત નકલ", "pramanit nakal", "નકલ", "સર્ટિફાઇડ રિપોર્ટ", "inspection"],
  },
  {
    baseKey: "closing_purshish",
    guId: "closing_purshish",
    enId: "closing_purshish",
    name_gu: "ક્લોઝિંગ પુરસીસ",
    name_en: "Closing Purshish",
    category: "General",
    description_gu: "પક્ષકાર તરફથી મૌખિક અને દસ્તાવેજી પુરાવો બંધ કરવાની ક્લોઝિંગ પુરસીસ",
    description_en: "Purshish submitted to formally close oral and documentary evidence on behalf of a party",
    keywords_gu: ["ક્લોઝિંગ પુરસીસ", "પુરાવો બંધ", "પુરસીસ", "પુરશિસ", "પુરાંત"],
    keywords_en: ["closing purshish", "closing purshis", "closure of evidence", "close evidence", "closing"],
    transliterations: ["closing purshish", "closing", "purshis", "purant", "puravo bandh"],
    aliases: [
      "closing",
      "purshis",
      "closing purshish",
      "ક્લોઝિંગ પુરસીસ",
      "Closing Purshish",
      "closing_purshish",
      "પુરસીસ",
      "પુરાવો બંધ",
    ],
  },
  {
    baseKey: "closing_argument_right_application",
    guId: "closing_argument_right_application",
    enId: "closing_argument_right_application",
    name_gu: "દલીલોનો હક બંધ કરાવવાની અરજી",
    name_en: "Application for Closing the Right to Make Arguments",
    category: "General",
    description_gu: "સામા પક્ષકારનો દલીલો કરવાનો હક બંધ કરાવવા બાબતની અરજી",
    description_en: "Application for closing the right of a party to make arguments",
    keywords_gu: ["દલીલોનો હક બંધ", "દલીલ હક બંધ", "હક બંધ", "દલીલો", "અરજી"],
    keywords_en: ["closing argument right", "close right to argue", "right to make arguments", "closing arguments", "arguments closure"],
    transliterations: ["dalilo no haq bandh", "dalilo no hak bandh", "haq bandh", "hak bandh"],
    aliases: [
      "dalilo no haq bandh",
      "dalilo no haq bandh karavani arji",
      "દલીલોનો હક બંધ કરાવવાની અરજી",
      "દલીલોનો હક બંધ",
      "closing argument right",
      "closing argument right application",
      "Application for Closing the Right to Make Arguments",
      "closing_argument_right_application",
    ],
  },
  {
    baseKey: "reopen_right_to_argue_application",
    guId: "reopen_right_to_argue_application",
    enId: "reopen_right_to_argue_application",
    name_gu: "દલીલો કરવા નો હક ફરીથી ખોલાવવાની અરજી",
    name_en: "Application for Reopening the Right to Make Arguments",
    category: "General",
    description_gu: "દલીલો કરવાનો હક ફરીથી ખોલવા બાબતની અરજી",
    description_en: "Application for reopening the right to make arguments",
    keywords_gu: ["દલીલો કરવા નો હક ફરીથી ખોલાવવાની અરજી", "દલીલોનો હક ફરી ખોલવા", "દલીલ હક ખોલવા", "હક ખોલવા", "દલીલો ફરીથી", "અરજી"],
    keywords_en: ["reopen right to argue", "reopen argument right", "right to make arguments", "reopening arguments", "reopen right to argue application"],
    transliterations: ["dalilo no haq kholavani", "dalilo no hak kholavani", "haq kholavani", "hak kholavani"],
    aliases: [
      "dalilo no haq kholavani",
      "dalilo no haq kholavani arji",
      "દલીલો કરવા નો હક ફરીથી ખોલાવવાની અરજી",
      "દલીલોનો હક ફરી ખોલવા",
      "reopen right to argue",
      "reopen right to argue application",
      "Application for Reopening the Right to Make Arguments",
      "reopen_right_to_argue_application",
    ],
  },
  {
    baseKey: "dd_karavani_arji",
    guId: "dd_karavani_arji",
    enId: "dd_karavani_arji",
    name_gu: "DD કરાવવાની અરજી",
    name_en: "Application for Dismissal of Case",
    category: "General",
    description_gu: "DD કરાવવાની અરજી (કેસ ડિસમીસ કરવા બાબત)",
    description_en: "Application for Dismissal of Case",
    keywords_gu: ["DD કરાવવાની અરજી", "DD કરાવવાની arji", "dd karavani arji", "કેસ ડિસમીસ", "ડિસમીસ", "ડી.ડી.", "ડિસમિસ ઇન ડિફોલ્ટ"],
    keywords_en: ["dismissal of case", "dd karavani arji", "application for dismissal of case", "dd", "dismiss in default"],
    transliterations: ["dd", "dd karavani arji", "dismiss", "case dismiss"],
    aliases: [
      "dd_karavani_arji",
      "dd_karavani_arji_gu",
      "dd_karavani_arji_en",
      "dd",
      "dismiss in default",
      "ડિસમિસ",
      "ડિસમિસ ઇન ડિફોલ્ટ",
      "ડી.ડી.",
      "DD કરાવવાની અરજી",
      "DD કરાવવાની arji",
      "dd karavani arji",
      "Application for Dismissal of Case",
      "કેસ ડિસમીસ કરવા બાબત",
    ],
  },
  {
    baseKey: "fs_right_closure_application",
    guId: "fs_right_closure_application",
    enId: "fs_right_closure_application",
    name_gu: "એફ.એસ.નો હક બંધ કરાવવાની અરજી",
    name_en: "Application for Closing Further Statement (F.S.) Right",
    category: "General",
    description_gu: "સામા પક્ષકારનો એફ.એસ. કરવાનો હક બંધ કરાવવા બાબતની અરજી",
    description_en: "Application for closing further statement (F.S.) right",
    keywords_gu: ["એફ.એસ.નો હક બંધ", "એફએસ હક બંધ", "હક બંધ", "એફ.એસ.", "અરજી"],
    keywords_en: ["closing further statement right", "closing fs right", "further statement closure", "fs right closure", "fs right closure application"],
    transliterations: ["fs no haq bandh", "fs no hak bandh", "fs haq bandh", "fs bandh"],
    aliases: [
      "fs no haq bandh",
      "fs no haq bandh karavani arji",
      "એફ.એસ.નો હક બંધ કરાવવાની અરજી",
      "એફ.એસ.નો હક બંધ કરવા બાબત",
      "એફ.એસ.નો હક બંધ",
      "closing further statement right",
      "fs right closure application",
      "Application for Closing Further Statement (F.S.) Right",
      "fs_right_closure_application",
    ],
  },
  {
    baseKey: "fs_right_reopen_application",
    guId: "fs_right_reopen_application",
    enId: "fs_right_reopen_application",
    name_gu: "એફ.એસ.નો હક ફરીથી ખોલવાની અરજી",
    name_en: "Application for Reopening Further Statement (F.S.) Right",
    category: "General",
    description_gu: "એફ.એસ. કરવાનો હક ફરીથી ખોલવા બાબતની અરજી",
    description_en: "Application for reopening further statement (F.S.) right",
    keywords_gu: ["એફ.એસ.નો હક ફરીથી ખોલવાની અરજી", "એફ.એસ.નો હક ફરી ખોલવા", "એફએસ હક ખોલવા", "હક ખોલવા", "એફ.એસ.", "અરજી"],
    keywords_en: ["reopening further statement right", "reopen fs right", "further statement reopening", "fs right reopen", "fs right reopen application", "reopening further statement (f.s.) right"],
    transliterations: ["fs no haq kholvani", "fs no hak kholvani", "fs haq kholva", "fs kholva"],
    aliases: [
      "fs no haq kholvani",
      "fs no haq kholvani arji",
      "એફ.એસ.નો હક ફરીથી ખોલવાની અરજી",
      "એફ.એસ.નો હક ફરીથી ખોલવા બાબત",
      "એફ.એસ.નો હક ખોલવા",
      "reopening further statement right",
      "fs right reopen application",
      "Application for Reopening Further Statement (F.S.) Right",
      "fs_right_reopen_application",
    ],
  },
  {
    baseKey: "document_parat_levani_arji",
    guId: "document_parat_levani_arji_gu",
    enId: "document_parat_levani_arji_en",
    name_gu: "દસ્તાવેજ પરત મેળવવા બાબતની અરજી",
    name_en: "Application for Return of Documents",
    category: "General",
    description_gu: "કોર્ટ રેકોર્ડ પર રજૂ કરેલ મૂળ દસ્તાવેજો બાંહેધરી આપી પરત મેળવવાની અરજી",
    description_en: "Application to return original documents produced on court record with undertaking",
    keywords_gu: ["દસ્તાવેજ પરત", "પરત મેળવવા", "મૂળ દસ્તાવેજ પરત", "કાગળો પાછા"],
    keywords_en: ["return of documents", "return documents", "take back documents", "original documents return"],
    transliterations: ["dastavej parat", "document return", "parat", "dastavej"],
    aliases: ["document_return", "parat", "return document", "દસ્તાવેજ પરત", "પરત મેળવવા"],
  },
  {
    baseKey: "document_swikaravani_arji",
    guId: "document_swikaravani_arji_gu",
    enId: "document_swikaravani_arji_en",
    name_gu: "દસ્તાવેજ રજૂ કરવા / સ્વીકારવાની અરજી",
    name_en: "Application for Production and Acceptance of Documents",
    category: "General",
    description_gu: "કેસના પુરાવા માટે કોર્ટ રેકોર્ડ પર નવા દસ્તાવેજો રજૂ કરી સ્વીકારવાની અરજી",
    description_en: "Application to produce and accept documents on court record as evidence",
    keywords_gu: ["દસ્તાવેજ રજૂ", "દસ્તાવેજ સ્વીકારવા", "રેકોર્ડ પર લેવા", "પુરાવા રજૂ કરવા"],
    keywords_en: ["production of documents", "acceptance of documents", "produce documents", "take on record", "file documents"],
    transliterations: ["dastavej swikarvani", "document production", "record par", "swikar"],
    aliases: ["document_on_record", "production", "દસ્તાવેજ રજૂ", "દસ્તાવેજ સ્વીકારવા", "record par"],
  },
  {
    baseKey: "exemption_arji",
    guId: "exemption_arji",
    enId: "exemption_arji",
    name_gu: "હાજરી મુક્તિ આપવા બાબત... (એક્ઝામ્પ્શન રીપોર્ટ)",
    name_en: "Application for Exemption from Personal Appearance (Exemption Report)",
    category: "Criminal",
    description_gu: "આજની તારીખે પક્ષકારની કોર્ટ સમક્ષ વ્યક્તિગત હાજરી માફીની અરજી (એક્ઝામ્પ્શન રીપોર્ટ)",
    description_en: "Application seeking exemption from personal appearance on the date of hearing (Exemption Report)",
    keywords_gu: ["હાજરી મુક્તિ", "હાજરી માફી", "એક્ઝામ્પ્શન રીપોર્ટ", "ગેરહાજર માફી", "બીમારી માફી", "વ્યક્તિગત હાજરી માફી"],
    keywords_en: ["exemption", "personal appearance", "dispense with attendance", "absence", "sick leave", "appearance exemption", "exemption report"],
    transliterations: ["hazari mukti", "hazari mafi", "hajiri mafi", "mafi", "exemption arji", "hajiri", "exemption report"],
    aliases: [
      "hazari_mafi_arji",
      "exemption",
      "exemption_arji",
      "exemption_arji_gu",
      "exemption_arji_en",
      "exemption_appearance",
      "exemption appearance",
      "exemption_application",
      "exemption report",
      "હાજરી માફી",
      "હાજરી મુક્તિ",
      "હાજરી મુક્તિ આપવા બાબત",
      "એક્ઝામ્પ્શન રીપોર્ટ",
      "હાજરી મુક્તિ આપવા બાબત... (એક્ઝામ્પ્શન રીપોર્ટ)",
      "હાજરી મુક્તિ આપવા બાબત અરજી (એક્ઝામ્પ્શન રીપોર્ટ)",
      "mafi",
      "hazari mafi",
    ],
  },
  {
    baseKey: "fs_no_haq_bandh_karvani_arji",
    guId: "fs_no_haq_bandh_karvani_arji_gu",
    enId: "fs_no_haq_bandh_karvani_arji_en",
    name_gu: "ફર્ધર સ્ટેટમેન્ટ (F.S.) હક્ક બંધ કરવાની અરજી",
    name_en: "Application to Close Further Statement (F.S.) Right",
    category: "Criminal",
    description_gu: "આરોપીનું ફર્ધર સ્ટેટમેન્ટ નોંધવાનો હક્ક બંધ કરવાની અરજી",
    description_en: "Application to close the right of accused to give further statement under section 313 Cr.P.C.",
    keywords_gu: ["ફર્ધર સ્ટેટમેન્ટ બંધ", "એફ.એસ. બંધ", "હક બંધ", "૩૧૩ નિવેદન બંધ"],
    keywords_en: ["close further statement", "close fs", "further statement closure", "statement of accused close"],
    transliterations: ["fs bandh", "further statement bandh", "fs close", "haq bandh"],
    aliases: ["fs_haq_bandh", "further statement", "એફ.એસ.", "હક બંધ", "fs close"],
  },
  {
    baseKey: "fs_no_haq_kholvani_arji",
    guId: "fs_no_haq_kholvani_arji_gu",
    enId: "fs_no_haq_kholvani_arji_en",
    name_gu: "ફર્ધર સ્ટેટમેન્ટ (F.S.) હક્ક ખોલવાની અરજી",
    name_en: "Application to Reopen Further Statement (F.S.) Right",
    category: "Criminal",
    description_gu: "બંધ થયેલ ફર્ધર સ્ટેટમેન્ટ નોંધવાનો હક્ક પુનઃ ખોલવાની અરજી",
    description_en: "Application to reopen the closed right of accused to record further statement under section 313 Cr.P.C.",
    keywords_gu: ["ફર્ધર સ્ટેટમેન્ટ ખોલવા", "એફ.એસ. ખોલવા", "હક ખોલવો", "૩૧૩ નિવેદન ફરીથી"],
    keywords_en: ["reopen further statement", "reopen fs", "further statement reopening"],
    transliterations: ["fs khol", "reopen fs", "further statement khol", "haq khol"],
    aliases: ["fs_haq_khol", "reopen fs", "એફ.એસ. ખોલવા", "fs khol", "reopen further statement"],
  },
  {
    baseKey: "jamin_bond_swikarvani_arji",
    guId: "jamin_bond_swikarvani_arji_gu",
    enId: "jamin_bond_swikarvani_arji_en",
    name_gu: "જામીન બોન્ડ સ્વીકારવા બાબતની અરજી",
    name_en: "Application for Acceptance of Bail Bond and Surety",
    category: "Criminal",
    description_gu: "જામીન હુકમ મુજબ જામીનદાર તથા બોન્ડ સ્વીકારી છુટકારો વોરંટ કાઢવાની અરજી",
    description_en: "Application to accept bail bond and surety pursuant to bail order and issue release warrant",
    keywords_gu: ["જામીન બોન્ડ", "જામીન સ્વીકારવા", "મુચરકો", "જામીનગીરી", "છુટકારો વોરંટ"],
    keywords_en: ["bail bond", "surety bond", "accept bail bond", "surety", "bail", "release warrant"],
    transliterations: ["jamin bond", "jamin", "bail", "surety", "mucharko"],
    aliases: ["jamin_bond", "bail bond", "જામીન બોન્ડ", "મુચરકો", "surety bond"],
  },
  {
    baseKey: "kam_board_par_levani_arji",
    guId: "kam_board_par_levani_arji",
    enId: "kam_board_par_levani_arji",
    name_gu: "કામ બોર્ડ પર લેવા બાબત",
    name_en: "Application for Taking the Matter on Board",
    category: "General",
    description_gu: "તાકીદના કારણોસર મુકરર તારીખ અગાઉ કેસ બોર્ડ પર વહેલો લેવાની અરજી",
    description_en: "Application to prepone the hearing and take the case on board on urgent grounds",
    keywords_gu: ["કામ બોર્ડ પર", "તાકીદની સુનાવણી", "વહેલી તારીખ", "બોર્ડ પર લેવા", "કામ બોર્ડ પર લેવા બાબત"],
    keywords_en: ["take on board", "preponement", "urgent hearing", "advance date", "early hearing", "taking the matter on board"],
    transliterations: ["kam board", "board par", "prepone", "kam board par levani"],
    aliases: ["kam_board", "preponement", "board par", "કામ બોર્ડ પર", "કામ બોર્ડ", "કામ બોર્ડ પર લેવા બાબત"],
  },
  {
    baseKey: "mudat_arji",
    guId: "mudat_arji",
    enId: "mudat_arji",
    name_gu: "મુદત અરજી",
    name_en: "Application for Adjournment",
    category: "General",
    description_gu: "આજની કોર્ટ મુદત મોકૂફ રાખી આગળની નવી તારીખ મેળવવાની અરજી",
    description_en: "Application seeking postponement/adjournment of today's court hearing date",
    keywords_gu: ["મુદ્દત", "મુદત અરજી", "તારીખ લંબાવવા", "સમય માંગવા", "મુદત"],
    keywords_en: ["adjournment", "adjourn", "postpone", "next date", "time extension", "hearing postponement", "time", "date"],
    transliterations: ["mudat", "muddad", "mudat arji", "adjournment", "ajournment"],
    aliases: [
      "mudat_arji",
      "mudat_arji_gu",
      "mudat_arji_en",
      "mudat",
      "adjournment",
      "મુદ્દત",
      "મુદત અરજી",
      "adjourn",
      "મુદ્દત અરજી",
      "મુદ્દત આપવા બાબત",
      "Application for Adjournment",
    ],
  },
  {
    baseKey: "saaxi_ne_summons",
    guId: "saaxi_ne_summons_gu",
    enId: "saaxi_ne_summons_en",
    name_gu: "સાક્ષીને સમન્સ કાઢવા બાબતની અરજી",
    name_en: "Application for Issuance of Witness Summons",
    category: "General",
    description_gu: "સાક્ષીને જુબાની કે દસ્તાવેજ રજૂ કરવા કોર્ટ સમક્ષ હાજર થવા સમન્સ કાઢવાની અરજી",
    description_en: "Application to issue court summons to call a witness for deposition or production of documents",
    keywords_gu: ["સાક્ષી સમન્સ", "સમન્સ કાઢવા", "સાક્ષી બોલાવવા", "પુરાવા માટે સાક્ષી"],
    keywords_en: ["witness summons", "issue summons", "call witness", "witness deposition", "summons"],
    transliterations: ["saaxi", "sakshi", "summons", "saaxi summons", "sakshi summons"],
    aliases: ["saaxi_summons", "witness summons", "સાક્ષી", "સમન્સ", "witness"],
  },
  {
    baseKey: "samadhan_purshish",
    guId: "samadhan_purshish_gu",
    enId: "samadhan_purshish_en",
    name_gu: "સમાધાન પુરશિસ (Compromise Purshis)",
    name_en: "Compromise Purshis (Settlement Terms)",
    category: "Civil",
    description_gu: "બંને પક્ષકારો વચ્ચે થયેલ આપસી સમજૂતી અને સમાધાનની શરતો નોંધવાની સંયુક્ત પુરશિસ",
    description_en: "Joint purshis submitted by both parties recording amicable settlement and terms of compromise",
    keywords_gu: ["સમાધાન", "પુરશિસ સમાધાન", "આપસી પતાવટ", "રાજીનામું", "સમાધાન શરતો"],
    keywords_en: ["compromise", "settlement", "compromise purshis", "amicable settlement", "settlement terms"],
    transliterations: ["samadhan", "compromise", "settlement", "samadh"],
    aliases: ["samadhan", "compromise", "settlement", "સમાધાન", "પુરશિસ સમાધાન"],
  },
  {
    baseKey: "ulat_tapas_no_haq_bandh_karavani_arji",
    guId: "ulat_tapas_no_haq_bandh_karavani_arji",
    enId: "ulat_tapas_no_haq_bandh_karavani_arji",
    name_gu: "ઉલટ તપાસનો હક બંધ કરવા બાબત",
    name_en: "Application to Close Cross-Examination Right",
    category: "General",
    description_gu: "સામાવાળાની સતત ગેરહાજરીના કારણે સાક્ષીની ઉલટતપાસ કરવાનો હક્ક બંધ કરવાની અરજી",
    description_en: "Application to close the right of cross-examination due to repeated delay and absence of opposite party",
    keywords_gu: ["ઉલટતપાસ બંધ", "હક બંધ ઉલટતપાસ", "ક્રોસ બંધ", "ઉલટ તપાસ સમાપ્ત", "ઉલટ તપાસનો હક બંધ કરવા બાબત"],
    keywords_en: ["close cross examination", "close cross", "cross-examination closure", "shut cross"],
    transliterations: ["ulat tapas bandh", "cross exam close", "ulat tapas", "cross close", "ulta tapas"],
    aliases: ["ulat_tapas_bandh", "ulta_tapas_no_haq_bandh_karavani_arji", "close cross examination", "ઉલટતપાસ બંધ", "હક બંધ ઉલટતપાસ", "ઉલટ તપાસનો હક બંધ કરવા બાબત"],
  },
  {
    baseKey: "ulat_tapas_no_haq_kholvani_arji",
    guId: "ulat_tapas_no_haq_kholvani_arji",
    enId: "ulat_tapas_no_haq_kholvani_arji",
    name_gu: "ઉલટ તપાસનો હક ફરીથી ખોલી આપવા બાબત",
    name_en: "Application to Reopen Cross-Examination Right",
    category: "General",
    description_gu: "બંધ થયેલ ઉલટ-તપાસ કરવાનો હક ફરીથી ખોલી ઉલટ-તપાસ કરવાની તક આપવાની અરજી",
    description_en: "Application to reopen the closed right of cross-examination and grant opportunity to cross-examine",
    keywords_gu: ["ઉલટતપાસ ખોલવા", "હક ખોલવો ઉલટતપાસ", "ક્રોસ ખોલવો", "સાક્ષી ફરી બોલાવવા", "ઉલટ તપાસનો હક ફરીથી ખોલી આપવા બાબત"],
    keywords_en: ["reopen cross examination", "reopen cross", "recall witness for cross", "cross-examination reopen"],
    transliterations: ["ulat tapas khol", "reopen cross", "ulat tapas", "cross reopen"],
    aliases: ["ulat_tapas_khol", "ulta_tapas_no_haq_kholvani_arji", "reopen cross examination", "ઉલટતપાસ ખોલવા", "હક ખોલવો ઉલટતપાસ", "ઉલટ તપાસનો હક ફરીથી ખોલી આપવા બાબત"],
  },
  {
    baseKey: "samadhan_purshish",
    guId: "samadhan_purshish",
    enId: "samadhan_purshish",
    name_gu: "સમાધાન પુરસીસ",
    name_en: "Settlement Purshish / Settlement Memo",
    category: "General",
    description_gu: "બંને પક્ષકારો વચ્ચે થયેલ પરસ્પર સમાધાન રેકોર્ડ પર લેવા બાબતની સમાધાન પુરસીસ",
    description_en: "Purshish / memo to place mutual settlement between parties on court record",
    keywords_gu: ["સમાધાન પુરસીસ", "સમાધાન પુરશીસ", "સમાધાન", "આપસી સમાધાન", "પુરસીસ"],
    keywords_en: ["settlement purshish", "settlement memo", "compromise purshish", "settlement", "compromise"],
    transliterations: ["samadhan purshish", "samadhan purshis", "samadhan"],
    aliases: ["samadhan", "compromise_purshish", "settlement_purshish", "settlement_memo", "સમાધાન પુરસીસ", "સમાધાન પુરશીસ", "સમાધાન"],
  },
  {
    baseKey: "undertaking",
    guId: "undertaking_gu",
    enId: "undertaking_en",
    name_gu: "બાંહેધરી પત્રક (Undertaking)",
    name_en: "Written Undertaking / Purshis",
    category: "General",
    description_gu: "કોર્ટની શરતોનું પાલન કરવાની ખાતરી આપતું લેખિત બાંહેધરી પત્રક",
    description_en: "Formal written undertaking submitted to the court promising compliance with judicial conditions",
    keywords_gu: ["બાંહેધરી", "બાહેધરી પત્રક", "વચનપત્ર", "ખાતરી પુરશિસ"],
    keywords_en: ["undertaking", "written undertaking", "assurance to court", "undertaking purshis"],
    transliterations: ["bahedhari", "banhedhari", "undertaking"],
    aliases: ["bahedhari", "undertaking purshis", "બાંહેધરી", "બાહેધરી પત્રક"],
  },
  {
    baseKey: "vakilatnama_civil",
    guId: "vakilatnama_civil",
    enId: "vakilatnama_civil",
    name_gu: "વકીલાતનામું (સિવિલ)",
    name_en: "Vakalatnama (Civil)",
    category: "Civil",
    description_gu: "દિવાની કાર્યવાહીમાં પક્ષકાર તરફથી એડવોકેટને અધિકૃત કરતું કાનૂની વકીલાતનામું",
    description_en: "Formal legal vakalatnama empowering an advocate to represent a client in civil proceedings",
    keywords_gu: ["વકીલાતનામું સિવિલ", "સિવિલ વકીલાતનામું", "વકીલ પત્ર", "મુખત્યારનામું"],
    keywords_en: ["vakalatnama civil", "civil vakalatnama", "power of attorney", "memo of appearance", "advocate appointment"],
    transliterations: ["vakalatnama", "vakilatnama", "vakil", "civil vakalatnama"],
    aliases: ["vakalatnama", "civil vakalatnama", "વકીલાતનામું", "સિવિલ વકીલાતનામું"],
  },
  {
    baseKey: "vakilatnama_criminal",
    guId: "vakilatnama_criminal",
    enId: "vakilatnama_criminal",
    name_gu: "વકીલાતનામું (ક્રિમિનલ)",
    name_en: "Vakalatnama (Criminal)",
    category: "Criminal",
    description_gu: "ફોજદારી કાર્યવાહીમાં આરોપી કે પક્ષકાર તરફથી એડવોકેટને બચાવ માટે રોકતું વકીલાતનામું",
    description_en: "Formal legal vakalatnama empowering an advocate to defend or represent a party in criminal proceedings",
    keywords_gu: ["વકીલાતનામું ક્રિમિનલ", "ફોજદારી વકીલાતનામું", "ક્રિમિનલ વકીલાતનામું"],
    keywords_en: ["vakalatnama criminal", "criminal vakalatnama", "defense advocate", "criminal appearance"],
    transliterations: ["vakalatnama", "vakilatnama", "vakil", "criminal vakalatnama"],
    aliases: ["criminal vakalatnama", "ક્રિમિનલ વકીલાતનામું"],
  },
  {
    baseKey: "warrant_no_hath_bido_apvani_arji",
    guId: "warrant_no_hath_bido_apvani_arji",
    enId: "warrant_no_hath_bido_apvani_arji",
    name_gu: "સમન્સ / વોરંટનો હાથબીડો આપવા બાબત",
    name_en: "Application for Issuance of Summons/Warrant Service Process",
    category: "Criminal",
    description_gu: "પોલીસ મારફતે ત્વરિત બજવણી માટે સમન્સ કે વોરંટનો સીધો હાથબીડો મેળવવાની અરજી",
    description_en: "Application to hand over summons or warrant directly to advocate/complainant for prompt service through police",
    keywords_gu: ["હાથબીડો", "સમન્સ હાથબીડો", "વોરંટ હાથબીડો", "સીધી બજવણી", "પોલીસ બજવણી", "સમન્સ / વોરંટનો હાથબીડો આપવા બાબત"],
    keywords_en: ["hand delivery", "handing over warrant", "direct service", "hath bido", "service through police", "summons warrant service process"],
    transliterations: ["hathbido", "hath bido", "warrant hathbido", "direct service"],
    aliases: ["warrant_hathbido", "hathbido", "direct service", "હાથબીડો", "સમન્સ હાથબીડો", "વોરંટ હાથબીડો", "સમન્સ / વોરંટનો હાથબીડો આપવા બાબત"],
  },
  {
    baseKey: "warrant_rad_karvani_arji",
    guId: "warrant_rad_karvani_arji",
    enId: "warrant_rad_karvani_arji",
    name_gu: "વોરંટ રદ કરાવવા બાબત",
    name_en: "Application for Cancellation of Warrant",
    category: "Criminal",
    description_gu: "કોર્ટ દ્વારા ઇસ્યુ થયેલ વોરંટ રદ કે રીકોલ કરવા યોગ્ય કારણો દર્શાવતી અરજી",
    description_en: "Application to cancel or recall a warrant issued against the accused on showing bona fide cause",
    keywords_gu: ["વોરંટ રદ", "વોરંટ રીકોલ", "વોરંટ કેન્સલ", "બિનજામીન વોરંટ રદ", "વોરંટ માફી", "વોરંટ રદ કરાવવા બાબત"],
    keywords_en: [
      "warrant cancellation",
      "cancel warrant",
      "cancellation of warrant",
      "warrant recall",
      "recall warrant",
      "cancel the warrant",
      "cancellation warrant",
      "cancel nbw",
    ],
    transliterations: ["warrant rad", "warrant", "warrent", "cancel warrant", "recall warrant"],
    aliases: [
      "warrant cancellation",
      "warrant_rad",
      "cancel warrant",
      "recall warrant",
      "warrant recall",
      "વોરંટ રદ",
      "વોરંટ રીકોલ",
      "વોરંટ રદ કરાવવા બાબત",
    ],
  },
  {
    baseKey: "dastaveji_purava_list",
    guId: "dastaveji_purava_list",
    enId: "dastaveji_purava_list",
    name_gu: "દસ્તાવેજી પુરાવા લીસ્ટ",
    name_en: "List of Documentary Evidence",
    category: "General",
    categories: ["Civil", "Criminal", "General"],
    description_gu: "કોર્ટમાં અસલ દસ્તાવેજી પુરાવા રજૂ કરવા માટેની ક્રમબદ્ધ દસ્તાવેજ યાદી સહિતની અરજી",
    description_en: "Application for submitting original documentary evidence along with an itemized document list before the Hon'ble Court",
    keywords_gu: [
      "દસ્તાવેજી પુરાવા લીસ્ટ",
      "દસ્તાવેજી પુરાવા લિસ્ટ",
      "પુરાવા લીસ્ટ",
      "અસલ દસ્તાવેજો",
      "દસ્તાવેજ યાદી",
      "પુરાવા રજૂ",
    ],
    keywords_en: [
      "list of documentary evidence",
      "documentary evidence",
      "document list",
      "evidence list",
      "purava list",
      "original documents",
    ],
    transliterations: ["dastaveji purava", "purava list", "dastaveji purava list", "evidence list"],
    aliases: [
      "dastaveji_purava_list",
      "purava_list",
      "list_of_documentary_evidence",
      "documentary_evidence_list",
      "evidence_list",
      "દસ્તાવેજી પુરાવા લીસ્ટ",
      "દસ્તાવેજી પુરાવા લિસ્ટ",
      "પુરાવા લીસ્ટ",
    ],
  },
  {
    baseKey: "withdraw_purshis",
    guId: "withdraw_purshis",
    enId: "withdraw_purshis",
    name_gu: "વિડ્રો પુરસીસ",
    name_en: "Withdrawal Purshis",
    category: "General",
    categories: ["Civil", "Criminal", "General"],
    description_gu: "પક્ષકારો વચ્ચે થયેલ સુખદ સમાધાનના આધારે કેસ પાછો ખેંચવા (વિડ્રો કરવા) કોર્ટમાં રજૂ કરવાની પુરસીસ",
    description_en: "Purshis submitted before the Hon'ble Court for withdrawing a case following an amicable settlement",
    keywords_gu: [
      "વિડ્રો પુરસીસ",
      "વિડ્રો પુરશીસ",
      "વિથડ્રો પુરસીસ",
      "કેસ પાછો ખેંચવા",
      "સમાધાન વિડ્રો",
      "પુરસીસ",
    ],
    keywords_en: [
      "withdrawal purshis",
      "withdraw purshis",
      "withdraw case",
      "case withdrawal",
      "settlement withdrawal",
      "purshis",
    ],
    transliterations: ["withdraw purshis", "widraw purshish", "withdraw", "withdrawal purshish"],
    aliases: [
      "withdraw_purshis",
      "withdrawal_purshis",
      "widraw_purshish",
      "withdraw",
      "withdrawal",
      "વિડ્રો પુરસીસ",
      "વિડ્રો પુરશીસ",
      "વિથડ્રો પુરસીસ",
    ],
  },
  {
    baseKey: "sogandnamu_nakal_mate",
    guId: "sogandnamu_nakal_mate",
    enId: "sogandnamu_nakal_mate",
    name_gu: "સોગંદનામું – પ્રમાણિત / અપ્રમાણિત નકલ મેળવવા માટે",
    name_en: "Affidavit for Obtaining Certified / Uncertified Copy",
    category: "General",
    categories: ["Civil", "Criminal", "General"],
    description_gu: "વકીલાતનામું દાખલ ન હોય તેવા કેસમાં સહી-સિક્કાવાળી પ્રમાણિત કે અપ્રમાણિત નકલ મેળવવા માટેનું સોગંદનામું",
    description_en: "Affidavit filed by a deponent without Vakalatnama on record to obtain a certified or uncertified copy of case documents",
    keywords_gu: [
      "સોગંદનામું",
      "પ્રમાણિત નકલ",
      "અપ્રમાણિત નકલ",
      "નકલ મેળવવા",
      "સોગંદનામું નકલ માટે",
    ],
    keywords_en: [
      "affidavit for obtaining certified uncertified copy",
      "certified copy affidavit",
      "uncertified copy affidavit",
      "affidavit for copy",
      "deponent affidavit",
    ],
    transliterations: ["sogandnamu", "sogand namu", "pramanit nakal sogandnamu", "nakal mate sogandnamu"],
    aliases: [
      "sogandnamu_nakal_mate",
      "affidavit_copy_application",
      "affidavit_for_copy",
      "affidavit_certified_uncertified_copy",
      "સોગંદનામું – પ્રમાણિત / અપ્રમાણિત નકલ મેળવવા માટે",
      "સોગંદનામું - પ્રમાણિત / અપ્રમાણિત નકલ મેળવવા માટે",
      "પ્રમાણિત અપ્રમાણિત નકલ સોગંદનામું",
    ],
  },
  {
    baseKey: "certified_uncertified_copy_application",
    guId: "certified_uncertified_copy_application",
    enId: "certified_uncertified_copy_application",
    name_gu: "પ્રમાણિત / અપ્રમાણિત નકલ મેળવવા બાબત",
    name_en: "Application for Obtaining Certified / Uncertified Copy",
    category: "General",
    categories: ["Civil", "Criminal", "General"],
    description_gu: "કેસમાંથી સહી-સિક્કાવાળી પ્રમાણિત અથવા અપ્રમાણિત નકલ મેળવવા માટેની અરજી",
    description_en: "Application for obtaining signed and sealed certified or uncertified copies of court documents",
    keywords_gu: [
      "પ્રમાણિત / અપ્રમાણિત નકલ મેળવવા બાબત",
      "પ્રમાણિત અપ્રમાણિત નકલ",
      "અપ્રમાણિત નકલ",
      "પ્રમાણિત નકલ",
      "નકલ મેળવવા",
    ],
    keywords_en: [
      "certified uncertified copy application",
      "application for obtaining certified uncertified copy",
      "uncertified copy",
      "certified uncertified report",
    ],
    transliterations: ["pramanit apramanit nakal", "certified uncertified report", "nakal arji"],
    aliases: [
      "certified_uncertified_copy_application",
      "certified uncertified report",
      "certified uncertified copy application",
      "પ્રમાણિત / અપ્રમાણિત નકલ મેળવવા બાબત",
      "પ્રમાણિત અપ્રમાણિત નકલ મેળવવા બાબત",
    ],
  },
];

/**
 * Find a logical template pair by baseKey, guId, enId, or raw id.
 */
export function findTemplatePair(idOrBaseKey?: string | null): TemplateLogicalPair | undefined {
  if (!idOrBaseKey) return undefined;
  const raw = String(idOrBaseKey).trim();
  const base = raw.replace(/_(gu|en)$/, "");
  return TEMPLATE_LOGICAL_PAIRS.find(
    (p) => p.baseKey === raw || p.guId === raw || p.enId === raw || p.baseKey === base
  );
}

/**
 * Resolve an id or baseKey to a specific language template ID.
 */
export function resolveTemplateId(idOrBaseKey: string, lang: "gu" | "en" = "gu"): string {
  if (!idOrBaseKey) return "";
  const raw = String(idOrBaseKey).trim();
  const pair = findTemplatePair(raw);
  if (pair) return lang === "gu" ? pair.guId : pair.enId;
  if (raw.endsWith(`_${lang}`)) return raw;
  return raw;
}

export function sortPairsByOrder(pairs: TemplateLogicalPair[], order?: string[] | null): TemplateLogicalPair[] {
  if (!Array.isArray(order) || order.length === 0) {
    return pairs;
  }
  const orderMap = new Map<string, number>();
  order.forEach((key, index) => {
    if (typeof key === "string" && key.trim()) {
      const k = key.trim();
      const base = k.replace(/_(gu|en)$/, "");
      orderMap.set(k, index);
      orderMap.set(base, index);
    }
  });
  return [...pairs].sort((a, b) => {
    const idxA = orderMap.has(a.baseKey) ? orderMap.get(a.baseKey)! : (orderMap.has(a.guId) ? orderMap.get(a.guId)! : (orderMap.has(a.enId) ? orderMap.get(a.enId)! : 9999));
    const idxB = orderMap.has(b.baseKey) ? orderMap.get(b.baseKey)! : (orderMap.has(b.guId) ? orderMap.get(b.guId)! : (orderMap.has(b.enId) ? orderMap.get(b.enId)! : 9999));
    return idxA - idxB;
  });
}

/**
 * Return the logical template pairs filtered and sorted according to an authoritative display order.
 * - If order is an empty array [], returns [] (all templates deleted/empty).
 * - If order is an array of IDs, only templates in the order are returned, sorted by that order.
 * - If order is null or undefined, returns the full default baseline TEMPLATE_LOGICAL_PAIRS.
 */
export const PERMANENTLY_DELETED_BASE_KEYS = new Set([
  "aanke_padvani_arji",
  "certified_report",
]);

export function getOrderedTemplatePairs(order?: string[] | null): TemplateLogicalPair[] {
  if (order === null || order === undefined) {
    return [...TEMPLATE_LOGICAL_PAIRS];
  }
  if (!Array.isArray(order) || order.length === 0) {
    return [];
  }
  const orderMap = new Map<string, number>();
  order.forEach((key, index) => {
    if (typeof key === "string" && key.trim()) {
      const k = key.trim();
      const base = k.replace(/_(gu|en)$/, "");
      orderMap.set(k, index);
      orderMap.set(base, index);
    }
  });

  const filtered = TEMPLATE_LOGICAL_PAIRS.filter(
    (p) => orderMap.has(p.baseKey) || orderMap.has(p.guId) || orderMap.has(p.enId)
  );

  return filtered.sort((a, b) => {
    const idxA = orderMap.has(a.baseKey) ? orderMap.get(a.baseKey)! : (orderMap.has(a.guId) ? orderMap.get(a.guId)! : (orderMap.has(a.enId) ? orderMap.get(a.enId)! : 9999));
    const idxB = orderMap.has(b.baseKey) ? orderMap.get(b.baseKey)! : (orderMap.has(b.guId) ? orderMap.get(b.guId)! : (orderMap.has(b.enId) ? orderMap.get(b.enId)! : 9999));
    return idxA - idxB;
  });
}

/**
 * Return active template pairs based on authoritative server published templates and display order.
 * 
 * Rules:
 * 1. If serverTemplates is provided as an array:
 *    - If serverTemplates is empty ([]), returns [] (all templates deleted/unpublished).
 *    - If serverTemplates has items, only templates matching server templates are returned.
 *      Preserves exact sequence of effectiveOrder (or serverTemplates order).
 *      Supports both known TEMPLATE_LOGICAL_PAIRS and dynamically added custom templates.
 * 2. If serverTemplates is null/undefined (e.g. initial load or network error):
 *    - Delegates to getOrderedTemplatePairs(order).
 */
export function getActiveTemplatePairs(
  serverTemplates?: any[] | null,
  order?: string[] | null
): TemplateLogicalPair[] {
  if (Array.isArray(serverTemplates)) {
    if (serverTemplates.length === 0) {
      return [];
    }

    const serverTemplateMap = new Map<string, any>();
    for (const t of serverTemplates) {
      const id = t?.id || t?.template_id;
      if (typeof id === "string" && id.trim()) {
        const clean = id.trim();
        serverTemplateMap.set(clean, t);
        const base = clean.replace(/_(gu|en)$/, "");
        if (!serverTemplateMap.has(base)) {
          serverTemplateMap.set(base, t);
        }
      }
    }

    const staticPairMap = new Map<string, TemplateLogicalPair>();
    for (const p of TEMPLATE_LOGICAL_PAIRS) {
      staticPairMap.set(p.baseKey, p);
      staticPairMap.set(p.guId, p);
      staticPairMap.set(p.enId, p);
    }

    const effectiveOrder = (Array.isArray(order) && order.length > 0)
      ? order
      : serverTemplates.map((t: any) => t?.id || t?.template_id).filter(Boolean);

    const orderedPairs: TemplateLogicalPair[] = [];
    const seenBaseKeys = new Set<string>();

    for (const item of effectiveOrder) {
      if (!item || typeof item !== "string") continue;
      const clean = item.trim();
      const base = clean.replace(/_(gu|en)$/, "");
      if (seenBaseKeys.has(base)) continue;

      const serverT = serverTemplateMap.get(clean) || serverTemplateMap.get(base);
      if (!serverT) continue;

      const pair = staticPairMap.get(clean) || staticPairMap.get(base);
      if (pair) {
        seenBaseKeys.add(pair.baseKey);
        const mergedCategories = Array.isArray(serverT.categories) && serverT.categories.length > 0
          ? serverT.categories
          : pair.categories;
        orderedPairs.push({
          ...pair,
          name_gu: serverT.name_gu || pair.name_gu,
          name_en: serverT.name_en || pair.name_en,
          category: serverT.category || pair.category,
          ...(mergedCategories ? { categories: mergedCategories } : {}),
          description_gu: serverT.description_gu !== undefined ? serverT.description_gu : pair.description_gu,
          description_en: serverT.description_en !== undefined ? serverT.description_en : pair.description_en,
        });
      } else {
        seenBaseKeys.add(base);
        orderedPairs.push({
          baseKey: base,
          guId: `${base}_gu`,
          enId: `${base}_en`,
          name_gu: serverT.name_gu || serverT.name_en || base,
          name_en: serverT.name_en || serverT.name_gu || base,
          category: serverT.category || "General",
          ...(Array.isArray(serverT.categories) && serverT.categories.length > 0 ? { categories: serverT.categories } : {}),
          description_gu: serverT.description_gu || "",
          description_en: serverT.description_en || "",
          keywords_gu: Array.isArray(serverT.keywords_gu) ? serverT.keywords_gu : [],
          keywords_en: Array.isArray(serverT.keywords_en) ? serverT.keywords_en : [],
          transliterations: Array.isArray(serverT.transliterations) ? serverT.transliterations : [],
          aliases: Array.isArray(serverT.aliases) ? serverT.aliases : [],
        });
      }
    }

    // Append any server templates not present in effectiveOrder
    for (const t of serverTemplates) {
      const id = t?.id || t?.template_id;
      if (!id || typeof id !== "string") continue;
      const clean = id.trim();
      const base = clean.replace(/_(gu|en)$/, "");
      if (seenBaseKeys.has(base)) continue;
      seenBaseKeys.add(base);

      const pair = staticPairMap.get(clean) || staticPairMap.get(base);
      if (pair) {
        const mergedCategories = Array.isArray(t.categories) && t.categories.length > 0
          ? t.categories
          : pair.categories;
        orderedPairs.push({
          ...pair,
          name_gu: t.name_gu || pair.name_gu,
          name_en: t.name_en || pair.name_en,
          category: t.category || pair.category,
          ...(mergedCategories ? { categories: mergedCategories } : {}),
          description_gu: t.description_gu !== undefined ? t.description_gu : pair.description_gu,
          description_en: t.description_en !== undefined ? t.description_en : pair.description_en,
        });
      } else {
        orderedPairs.push({
          baseKey: base,
          guId: `${base}_gu`,
          enId: `${base}_en`,
          name_gu: t.name_gu || t.name_en || base,
          name_en: t.name_en || t.name_gu || base,
          category: t.category || "General",
          ...(Array.isArray(t.categories) && t.categories.length > 0 ? { categories: t.categories } : {}),
          description_gu: t.description_gu || "",
          description_en: t.description_en || "",
          keywords_gu: Array.isArray(t.keywords_gu) ? t.keywords_gu : [],
          keywords_en: Array.isArray(t.keywords_en) ? t.keywords_en : [],
          transliterations: Array.isArray(t.transliterations) ? t.transliterations : [],
          aliases: Array.isArray(t.aliases) ? t.aliases : [],
        });
      }
    }

    return orderedPairs;
  }

  // Fallback when serverTemplates is null/undefined
  return getOrderedTemplatePairs(order);
}

